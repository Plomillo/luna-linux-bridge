import json
import hashlib
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))

from runtime.uf_factory import MissionError, create_plan, manufacture_data_knowledge, manufacture_family_template, manufacture_python_software, scaffold_project, seal_workspace, validate_mission, validate_workspace, verify_plan


def mission(**overrides):
    value = {
        "mission_id": "UF-PROJ-0001",
        "title": "Create a cross-platform utility",
        "objective": "Manufacture a tested software utility",
        "operation": "manufacture",
        "product_families": ["F02"],
        "knowledge_domains": ["D01"],
        "acceptance_criteria": ["CLI starts", "Unit tests pass"],
        "constraints": ["No modification outside project workspace"],
    }
    value.update(overrides)
    return value



def isolated_acceptance_pass(timeout_seconds=30):
    stdout = "UF_TESTS_RUN=2\\n"
    stderr = "Ran 2 tests in 0.01s\\n"
    controls = {
        "network": "NONE", "root_filesystem": "READ_ONLY", "workspace_mount": "READ_ONLY",
        "user": "65534:65534", "capabilities": "ALL_DROPPED", "no_new_privileges": True,
        "pids_limit": 64, "memory_limit": "512m", "cpu_limit": 1,
        "tmpfs": "/tmp 64m noexec,nosuid,nodev", "stdin": "DEVNULL",
        "environment_forwarding": "NONE",
    }
    return {
        "schema_version": "1.0", "runner": "UF-DOCKER-ACCEPTANCE-V1",
        "image": "registry.example/uf/python@sha256:" + "a" * 64,
        "result": "PASS", "exit_code": 0, "timed_out": False, "output_limited": False,
        "stdout": stdout, "stderr": stderr,
        "stdout_sha256": hashlib.sha256(stdout.encode()).hexdigest(),
        "stderr_sha256": hashlib.sha256(stderr.encode()).hexdigest(),
        "output_bytes": len(stdout.encode()) + len(stderr.encode()),
        "timeout_seconds": timeout_seconds, "isolation_controls": controls,
        "certification_status": "NOT_CERTIFIED",
    }

class FactoryRuntimeTests(unittest.TestCase):
    def test_execute_engine_cli_writes_authenticated_receipt(self):
        import json
        import tempfile
        from runtime.uf_factory import main
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            payload = root / "payload.json"
            authorization = root / "authorization.json"
            output = root / "receipt.json"
            payload.write_text(json.dumps({"values": [0.0, 1.0, -1.0], "max_abs_error": 0.01}), encoding="utf-8")
            authorization.write_text(json.dumps({"approved": True, "mission_id": "UF-PROJ-9001", "engine_ids": ["M19"], "authorization_id": "CLI-TEST-01"}), encoding="utf-8")
            code = main(["execute-engine", "M19", "UF-PROJ-9001", str(payload), str(authorization), "--out", str(output)])
            receipt = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertEqual(receipt["engine_id"], "M19")
        self.assertEqual(receipt["result"]["quality_gate"], "PASS")
        self.assertEqual(len(receipt["receipt_sha256"]), 64)

    def test_valid_mission_generates_deterministic_engine_selection(self):
        plan = create_plan(mission())
        self.assertIn("M04", plan["selected_engines"])
        self.assertIn("M14", plan["selected_engines"])
        self.assertFalse(plan["execution_authorized"])
        self.assertEqual(plan["certification_status"], "NOT_APPLICABLE")
        self.assertTrue(verify_plan(plan))

    def test_multimedia_selects_media_engines_and_contract(self):
        plan = create_plan(mission(product_families=["F14"], knowledge_domains=["D07"]))
        self.assertTrue({"M25", "M26", "M27"}.issubset(plan["selected_engines"]))
        self.assertIn("C11", plan["contracts"])

    def test_repair_requires_versioned_source_artifact(self):
        with self.assertRaises(MissionError):
            validate_mission(mission(operation="repair"))
        valid = mission(operation="repair", source_artifact={"uri": "workspace/app", "version": "1.0.0"})
        self.assertEqual(validate_mission(valid)["operation_id"], "O02")

    def test_unknown_identifier_fails_closed(self):
        with self.assertRaises(MissionError):
            validate_mission(mission(product_families=["F99"]))

    def test_acceptance_criteria_are_mandatory(self):
        with self.assertRaises(MissionError):
            validate_mission(mission(acceptance_criteria=[]))

    def test_plan_tampering_is_detected(self):
        plan = create_plan(mission())
        plan["selected_engines"].append("M27")
        with self.assertRaises(MissionError):
            verify_plan(plan)

    def test_planner_never_authorizes_execution(self):
        plan = create_plan(mission())
        plan["execution_authorized"] = True
        with self.assertRaises(MissionError):
            verify_plan(plan)

    def test_scaffold_creates_project_artifacts_without_authorizing_execution(self):
        with tempfile.TemporaryDirectory() as temp:
            project = scaffold_project(mission(), Path(temp))
            self.assertEqual(project.name, "UF-PROJ-0001")
            for name in ("mission.json", "plan.json", "project.manifest.json", "README.md"):
                self.assertTrue((project / name).is_file())
            manifest = json.loads((project / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["lifecycle_state"], "SPECIFIED")
            self.assertFalse(manifest["execution_authorized"])
            self.assertEqual(manifest["certification_status"], "NOT_APPLICABLE")

    def test_scaffold_refuses_to_overwrite_existing_project(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "UF-PROJ-0001"
            project.mkdir()
            sentinel = project / "keep.txt"
            sentinel.write_text("preserve", encoding="utf-8")
            with self.assertRaises(MissionError):
                scaffold_project(mission(), Path(temp))
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "preserve")

    def test_scaffold_rejects_path_traversal_mission_id(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(MissionError):
                scaffold_project(mission(mission_id="../escape"), Path(temp))
            self.assertEqual(list(Path(temp).iterdir()), [])

    def test_python_adapter_generates_a_real_package_and_test_suite(self):
        with tempfile.TemporaryDirectory() as temp:
            project = manufacture_python_software(mission(), Path(temp))
            package = project / "src" / "uf_uf_proj_0001"
            self.assertTrue((package / "cli.py").is_file())
            self.assertTrue((package / "__main__.py").is_file())
            self.assertTrue((project / "pyproject.toml").is_file())
            self.assertTrue((project / "tests" / "test_generated_project.py").is_file())
            manifest = json.loads((project / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["factory_adapter"], "python-software-v1")
            self.assertFalse(manifest["execution_authorized"])

    def test_python_adapter_rejects_non_software_family(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(MissionError):
                manufacture_python_software(mission(product_families=["F14"], knowledge_domains=["D07"]), Path(temp))
            self.assertEqual(list(Path(temp).iterdir()), [])


    def test_data_knowledge_adapter_generates_schema_dataset_and_validator(self):
        request = mission(
            mission_id="UF-PROJ-0002",
            title="Create a research dataset",
            objective="Create a structured dataset with record validation",
            product_families=["F06"],
            knowledge_domains=["D01", "D08"],
        )
        with tempfile.TemporaryDirectory() as temp:
            project = manufacture_data_knowledge(request, Path(temp))
            self.assertTrue((project / "schemas" / "record.schema.json").is_file())
            self.assertTrue((project / "data.json").is_file())
            self.assertTrue((project / "src" / "uf_data_project" / "validation.py").is_file())
            self.assertTrue((project / "tests" / "test_validation.py").is_file())
            manifest = json.loads((project / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["factory_adapter"], "data-knowledge-v1")
            self.assertFalse(manifest["execution_authorized"])

    def test_data_adapter_rejects_unsupported_family(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(MissionError):
                manufacture_data_knowledge(mission(), Path(temp))
            self.assertEqual(list(Path(temp).iterdir()), [])


    def test_family_template_adapters_cover_remaining_twelve_families(self):
        families = ["F01", "F03", "F04", "F05", "F07", "F08", "F09", "F10", "F11", "F12", "F13", "F14"]
        with tempfile.TemporaryDirectory() as temp:
            for index, family in enumerate(families, start=10):
                request = mission(
                    mission_id=f"UF-PROJ-{index:04d}",
                    product_families=[family],
                    knowledge_domains=["D01"] if family not in {"F10", "F14"} else ["D07"],
                )
                project = manufacture_family_template(request, Path(temp))
                manifest = json.loads((project / "project.manifest.json").read_text(encoding="utf-8"))
                self.assertEqual(manifest["factory_adapter"], "family-template-v1")
                self.assertTrue(manifest["artifacts"])
                for artifact in manifest["artifacts"]:
                    artifact_path = project / artifact["path"]
                    self.assertTrue(artifact_path.is_file())
                    if "sha256" in artifact:
                        import hashlib
                        self.assertEqual(hashlib.sha256(artifact_path.read_bytes()).hexdigest(), artifact["sha256"])
                self.assertFalse(manifest["execution_authorized"])

    def test_family_template_adapter_rejects_f02_and_multi_family_missions(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(MissionError):
                manufacture_family_template(mission(), Path(temp))
            with self.assertRaises(MissionError):
                manufacture_family_template(mission(product_families=["F01", "F03"]), Path(temp))
            self.assertEqual(list(Path(temp).iterdir()), [])


    def test_workspace_seal_and_validation_capture_integrity_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            project = manufacture_python_software(mission(), Path(temp))
            hashes = seal_workspace(project)
            self.assertIn("mission.json", hashes)
            report = validate_workspace(project)
            self.assertEqual(report["result"], "PASS")
            self.assertFalse(report["execution_authorized"])
            self.assertEqual(report["certification_status"], "NOT_CERTIFIED")
            self.assertTrue((project / "evidence" / "workspace-validation.json").is_file())

    def test_workspace_validation_detects_artifact_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            project = manufacture_python_software(mission(), Path(temp))
            seal_workspace(project)
            target = project / "README.md"
            target.write_text(target.read_text(encoding="utf-8") + "tampered\\n", encoding="utf-8")
            with self.assertRaises(MissionError):
                validate_workspace(project)

    def test_workspace_validation_requires_sealing(self):
        with tempfile.TemporaryDirectory() as temp:
            project = scaffold_project(mission(), Path(temp))
            with self.assertRaises(MissionError):
                validate_workspace(project)


class PythonPipelineTests(unittest.TestCase):
    def test_authorized_pipeline_compiles_tests_and_emits_zip_receipt(self):
        from runtime.software_pipeline import verify_python_workspace
        stdout = "UF_TESTS_RUN=2\\n"
        stderr = "Ran 2 tests in 0.01s\\n"
        controls = {
            "network": "NONE", "root_filesystem": "READ_ONLY", "workspace_mount": "READ_ONLY",
            "user": "65534:65534", "capabilities": "ALL_DROPPED", "no_new_privileges": True,
            "pids_limit": 64, "memory_limit": "512m", "cpu_limit": 1,
            "tmpfs": "/tmp 64m noexec,nosuid,nodev", "stdin": "DEVNULL",
            "environment_forwarding": "NONE",
        }
        isolated = {
            "schema_version": "1.0", "runner": "UF-DOCKER-ACCEPTANCE-V1",
            "image": "registry.example/uf/python@sha256:" + "a" * 64,
            "result": "PASS", "exit_code": 0, "timed_out": False, "output_limited": False,
            "stdout": stdout, "stderr": stderr,
            "stdout_sha256": hashlib.sha256(stdout.encode()).hexdigest(),
            "stderr_sha256": hashlib.sha256(stderr.encode()).hexdigest(),
            "output_bytes": len(stdout.encode()) + len(stderr.encode()),
            "timeout_seconds": 30, "isolation_controls": controls,
            "certification_status": "NOT_CERTIFIED",
        }
        with tempfile.TemporaryDirectory() as temp:
            workspace = manufacture_python_software(mission(), Path(temp))
            auth = {"approved": True, "mission_id": "UF-PROJ-0001", "operation": "VERIFY_PYTHON_PRODUCT", "authorization_id": "TEST-AUTH-01"}
            with patch("runtime.isolated_acceptance.run_acceptance_suite", return_value=isolated) as isolated_runner:
                with patch("runtime.isolated_acceptance.run_acceptance_suite", return_value=isolated_acceptance_pass()):
                receipt = verify_python_workspace(workspace, auth)
            isolated_runner.assert_called_once_with(workspace, timeout_seconds=30, output_limit_bytes=1_000_000)
            self.assertEqual(receipt["result"], "PASS")
            self.assertTrue(receipt["tests_executed"])
            self.assertEqual(receipt["tests_run"], 2)
            self.assertEqual(receipt["execution_boundary"], "UF-DOCKER-ACCEPTANCE-V1")
            self.assertEqual(receipt["acceptance_image"], isolated["image"])
            self.assertEqual(receipt["isolation_controls"], controls)
            self.assertIn("pyproject.toml", receipt["artifact"]["included_files"])
            self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256((workspace / "artifacts" / "python-product.zip").read_bytes()).hexdigest())
            import zipfile
            with zipfile.ZipFile(workspace / "artifacts" / "python-product.zip") as package:
                packaged_readme = package.read("README.md").decode("utf-8")
                self.assertIn("UF authorized pipeline verification", packaged_readme)
                self.assertIn("digest-pinned Docker acceptance", packaged_readme)
            self.assertTrue((workspace / "evidence" / "python-pipeline-receipt.json").is_file())
            self.assertIn("Docker/container isolation", receipt["limitations"][0])

    def test_f02_refuses_host_fallback_when_isolated_runner_is_unavailable(self):
        from runtime.software_pipeline import verify_python_workspace, PipelineError
        from runtime.isolated_acceptance import IsolationError
        with tempfile.TemporaryDirectory() as temp:
            workspace = manufacture_python_software(mission(), Path(temp))
            auth = {"approved": True, "mission_id": "UF-PROJ-0001", "operation": "VERIFY_PYTHON_PRODUCT", "authorization_id": "NO-DOCKER"}
            with patch("runtime.isolated_acceptance.run_acceptance_suite", side_effect=IsolationError("Docker unavailable")):
                with self.assertRaisesRegex(PipelineError, "refusing host execution"):
                    verify_python_workspace(workspace, auth)
            self.assertFalse((workspace / "artifacts" / "python-product.zip").exists())
            self.assertFalse((workspace / "evidence" / "python-pipeline-receipt.json").exists())

    def test_pipeline_rejects_missing_or_wrong_authorization(self):
        from runtime.software_pipeline import verify_python_workspace, PipelineError
        with tempfile.TemporaryDirectory() as temp:
            workspace = manufacture_python_software(mission(), Path(temp))
            with self.assertRaises(PipelineError):
                verify_python_workspace(workspace, {"approved": False, "mission_id": "UF-PROJ-0001", "operation": "VERIFY_PYTHON_PRODUCT", "authorization_id": "NO"})
            with self.assertRaises(PipelineError):
                verify_python_workspace(workspace, {"approved": True, "mission_id": "UF-PROJ-9999", "operation": "VERIFY_PYTHON_PRODUCT", "authorization_id": "WRONG"})
            test_file = workspace / "tests" / "test_generated_project.py"
            test_file.write_text("# no tests discovered\\n", encoding="utf-8")
            with self.assertRaises(PipelineError):
                verify_python_workspace(workspace, {"approved": True, "mission_id": "UF-PROJ-0001", "operation": "VERIFY_PYTHON_PRODUCT", "authorization_id": "EMPTY-TESTS"})

    def test_pipeline_rejects_non_python_adapter(self):
        from runtime.software_pipeline import verify_python_workspace, PipelineError
        request = mission(mission_id="UF-PROJ-0002", product_families=["F06"], knowledge_domains=["D01", "D08"])
        with tempfile.TemporaryDirectory() as temp:
            workspace = manufacture_data_knowledge(request, Path(temp))
            auth = {"approved": True, "mission_id": "UF-PROJ-0002", "operation": "VERIFY_PYTHON_PRODUCT", "authorization_id": "TEST-AUTH-02"}
            with self.assertRaises(PipelineError):
                verify_python_workspace(workspace, auth)


class DataPipelineTests(unittest.TestCase):
    @staticmethod
    def _workspace(root):
        request = mission(mission_id="UF-PROJ-0060", product_families=["F06"], knowledge_domains=["D01", "D08"])
        workspace = manufacture_data_knowledge(request, root)
        schema = {
            "type": "object",
            "required": ["id", "score"],
            "properties": {
                "id": {"type": "integer", "minimum": 1},
                "score": {"type": "number", "minimum": 0, "maximum": 100},
            },
            "additionalProperties": False,
        }
        (workspace / "schemas" / "record.schema.json").write_text(json.dumps(schema), encoding="utf-8")
        return workspace

    @staticmethod
    def _authorization():
        return {
            "approved": True,
            "mission_id": "UF-PROJ-0060",
            "operation": "INGEST_DATASET",
            "engine_ids": ["M09"],
            "authorization_id": "F06-TEST-AUTH",
        }

    def test_f06_pipeline_validates_and_atomically_publishes_dataset(self):
        from runtime.data_pipeline import ingest_and_validate_dataset
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "records.json"
            source.write_text('[{"id":1,"score":99.5},{"id":2,"score":0}]', encoding="utf-8")
            receipt = ingest_and_validate_dataset(workspace, source, self._authorization())
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["valid_records"], 2)
            self.assertEqual(receipt["invalid_records"], 0)
            self.assertTrue(receipt["dataset_published"])
            output = workspace / "artifacts" / "records.json"
            self.assertTrue(output.is_file())
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), [{"id": 1, "score": 99.5}, {"id": 2, "score": 0}])
            self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256(output.read_bytes()).hexdigest())
            self.assertTrue((workspace / "evidence" / "data-ingestion-receipt.json").is_file())

    def test_f06_pipeline_rejects_invalid_records_without_publishing(self):
        from runtime.data_pipeline import ingest_and_validate_dataset
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "records.json"
            source.write_text('[{"id":1,"score":101}]', encoding="utf-8")
            receipt = ingest_and_validate_dataset(workspace, source, self._authorization())
            self.assertEqual(receipt["result"], "FAIL")
            self.assertFalse(receipt["dataset_published"])
            self.assertFalse((workspace / "artifacts" / "records.json").exists())
            self.assertEqual(receipt["invalid_records"], 1)
            self.assertTrue((workspace / "evidence" / "data-ingestion-receipt.json").is_file())

    def test_f06_pipeline_requires_exact_mission_operation_and_engine_authorization(self):
        from runtime.data_pipeline import ingest_and_validate_dataset, DataPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "records.json"
            source.write_text('[]', encoding="utf-8")
            bad = dict(self._authorization(), mission_id="UF-PROJ-9999")
            with self.assertRaises(DataPipelineError):
                ingest_and_validate_dataset(workspace, source, bad)
            bad = dict(self._authorization(), engine_ids=["M09", "M14"])
            with self.assertRaises(DataPipelineError):
                ingest_and_validate_dataset(workspace, source, bad)

    def test_f06_pipeline_rejects_duplicate_json_keys(self):
        from runtime.data_pipeline import ingest_and_validate_dataset, DataPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "records.json"
            source.write_text('[{"id":1,"id":2,"score":4}]', encoding="utf-8")
            with self.assertRaises(DataPipelineError):
                ingest_and_validate_dataset(workspace, source, self._authorization())
            self.assertFalse((workspace / "artifacts" / "records.json").exists())

    def test_f06_pipeline_rejects_symlinked_schema(self):
        from runtime.data_pipeline import ingest_and_validate_dataset, DataPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            schema = workspace / "schemas" / "record.schema.json"
            schema.unlink()
            external = root / "external-schema.json"
            external.write_text('{"type":"object"}', encoding="utf-8")
            schema.symlink_to(external)
            source = root / "records.json"
            source.write_text('[]', encoding="utf-8")
            with self.assertRaises(DataPipelineError):
                ingest_and_validate_dataset(workspace, source, self._authorization())



class ModelPipelineTests(unittest.TestCase):
    @staticmethod
    def _workspace(root):
        request = mission(
            mission_id="UF-PROJ-0030",
            title="Train a linear regression model",
            objective="Train and hold out evaluate a bounded regression model",
            product_families=["F03"],
            knowledge_domains=["D01", "D02", "D04"],
        )
        return manufacture_family_template(request, root)

    @staticmethod
    def _authorization():
        return {
            "approved": True,
            "mission_id": "UF-PROJ-0030",
            "operation": "TRAIN_LINEAR_REGRESSION",
            "engine_ids": ["M08"],
            "authorization_id": "F03-TEST-AUTH",
        }

    @staticmethod
    def _dataset():
        return {
            "training_data": [
                {"features": [0], "target": 1},
                {"features": [1], "target": 3},
                {"features": [2], "target": 5},
                {"features": [3], "target": 7},
                {"features": [4], "target": 9},
            ],
            "validation_data": [
                {"features": [5], "target": 11},
                {"features": [6], "target": 13},
            ],
            "epochs": 500,
            "learning_rate": 0.01,
        }

    def test_f03_pipeline_trains_model_and_evaluates_disjoint_holdout(self):
        from runtime.model_pipeline import train_linear_regression
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            dataset_path = root / "dataset.json"
            dataset_path.write_text(json.dumps(self._dataset()), encoding="utf-8")
            receipt = train_linear_regression(workspace, dataset_path, self._authorization())
            self.assertEqual(receipt["result"], "TRAINED_EVALUATED")
            self.assertTrue(receipt["validation_split_disjoint"])
            self.assertEqual(receipt["validation_sample_count"], 2)
            model_path = workspace / "artifacts" / "linear-regression-model.json"
            self.assertTrue(model_path.is_file())
            self.assertEqual(receipt["model_sha256"], hashlib.sha256(model_path.read_bytes()).hexdigest())
            model = json.loads(model_path.read_text(encoding="utf-8"))
            self.assertEqual(model["model_type"], "bounded_linear_regression")
            self.assertEqual(model["certification_status"], "NOT_CERTIFIED")
            self.assertTrue((workspace / "evidence" / "model-training-receipt.json").is_file())

    def test_f03_pipeline_rejects_training_holdout_leakage(self):
        from runtime.model_pipeline import train_linear_regression, ModelPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            dataset = self._dataset()
            dataset["validation_data"][0] = dict(dataset["training_data"][0])
            dataset_path = root / "dataset.json"
            dataset_path.write_text(json.dumps(dataset), encoding="utf-8")
            with self.assertRaises(ModelPipelineError):
                train_linear_regression(workspace, dataset_path, self._authorization())
            self.assertFalse((workspace / "artifacts" / "linear-regression-model.json").exists())

    def test_f03_pipeline_rejects_wrong_engine_authorization(self):
        from runtime.model_pipeline import train_linear_regression, ModelPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            dataset_path = root / "dataset.json"
            dataset_path.write_text(json.dumps(self._dataset()), encoding="utf-8")
            bad_auth = dict(self._authorization(), engine_ids=["M19"])
            with self.assertRaises(ModelPipelineError):
                train_linear_regression(workspace, dataset_path, bad_auth)

    def test_f03_pipeline_rejects_duplicate_json_keys(self):
        from runtime.model_pipeline import train_linear_regression, ModelPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            dataset_path = root / "dataset.json"
            dataset_path.write_text('{"training_data":[],"training_data":[],"validation_data":[{"features":[1],"target":2}]}', encoding="utf-8")
            with self.assertRaises(ModelPipelineError):
                train_linear_regression(workspace, dataset_path, self._authorization())
            self.assertFalse((workspace / "artifacts" / "linear-regression-model.json").exists())

    def test_f03_pipeline_rejects_invalid_holdout_dimensions(self):
        from runtime.model_pipeline import train_linear_regression, ModelPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            dataset = self._dataset()
            dataset["validation_data"][0]["features"] = [1, 2]
            dataset_path = root / "dataset.json"
            dataset_path.write_text(json.dumps(dataset), encoding="utf-8")
            with self.assertRaises(ModelPipelineError):
                train_linear_regression(workspace, dataset_path, self._authorization())



class MediaPipelineTests(unittest.TestCase):
    @staticmethod
    def _workspace(root):
        request = mission(
            mission_id="UF-PROJ-0014",
            title="Transform and normalize multimedia assets",
            objective="Apply bounded deterministic media transformations",
            product_families=["F14"],
            knowledge_domains=["D07"],
        )
        return manufacture_family_template(request, root)

    def test_f14_ppm_transform_changes_pixels_and_emits_receipt(self):
        from runtime.media_pipeline import transform_ppm_image
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "input.ppm"
            header = b"P6\n2 1\n255\n"
            original_pixels = bytes([255, 0, 0, 0, 255, 0])
            source.write_bytes(header + original_pixels)
            auth = {
                "approved": True, "mission_id": "UF-PROJ-0014",
                "operation": "TRANSFORM_IMAGE", "engine_ids": ["M25"],
                "authorization_id": "F14-IMAGE-AUTH",
            }
            receipt = transform_ppm_image(workspace, source, "flip_horizontal", auth)
            output = workspace / receipt["artifact"]["path"]
            self.assertEqual(receipt["engine_id"], "M25")
            self.assertEqual(receipt["transform"], "flip_horizontal")
            self.assertEqual(output.read_bytes(), header + bytes([0, 255, 0, 255, 0, 0]))
            self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256(output.read_bytes()).hexdigest())
            self.assertTrue((workspace / "evidence" / "image-transform-receipt.json").is_file())

    def test_f14_wav_normalization_is_reinspected_after_transform(self):
        import io
        import struct
        import wave
        from runtime.media_pipeline import normalize_wav_audio
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "input.wav"
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(8000)
                wav.writeframes(struct.pack("<hhh", 1000, -1000, 500))
            source.write_bytes(buffer.getvalue())
            auth = {
                "approved": True, "mission_id": "UF-PROJ-0014",
                "operation": "NORMALIZE_AUDIO", "engine_ids": ["M26"],
                "authorization_id": "F14-AUDIO-AUTH",
            }
            receipt = normalize_wav_audio(workspace, source, 0.5, auth)
            output = workspace / receipt["artifact"]["path"]
            self.assertEqual(receipt["engine_id"], "M26")
            self.assertTrue(0.48 <= receipt["output_peak_normalized"] <= 0.51)
            self.assertTrue(output.is_file())
            self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256(output.read_bytes()).hexdigest())
            self.assertTrue((workspace / "evidence" / "audio-normalization-receipt.json").is_file())

    def test_f14_media_pipelines_reject_cross_mission_or_engine_authorization(self):
        from runtime.media_pipeline import transform_ppm_image, MediaPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "input.ppm"
            source.write_bytes(b"P6\n1 1\n255\n" + bytes([1, 2, 3]))
            auth = {
                "approved": True, "mission_id": "UF-PROJ-9999",
                "operation": "TRANSFORM_IMAGE", "engine_ids": ["M25"],
                "authorization_id": "WRONG-MISSION",
            }
            with self.assertRaises(MediaPipelineError):
                transform_ppm_image(workspace, source, "flip_horizontal", auth)
            self.assertFalse((workspace / "artifacts" / "media").exists())

    def test_f14_pipeline_rejects_unsupported_transform_and_audio_format(self):
        import wave
        from runtime.media_pipeline import transform_ppm_image, normalize_wav_audio, MediaPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "input.ppm"
            source.write_bytes(b"P6\n1 1\n255\n" + bytes([1, 2, 3]))
            image_auth = {
                "approved": True, "mission_id": "UF-PROJ-0014",
                "operation": "TRANSFORM_IMAGE", "engine_ids": ["M25"],
                "authorization_id": "AUTH-IMAGE",
            }
            with self.assertRaises(MediaPipelineError):
                transform_ppm_image(workspace, source, "sharpen", image_auth)
            audio = root / "invalid.wav"
            audio.write_bytes(b"not-wav")
            audio_auth = {
                "approved": True, "mission_id": "UF-PROJ-0014",
                "operation": "NORMALIZE_AUDIO", "engine_ids": ["M26"],
                "authorization_id": "AUTH-AUDIO",
            }
            with self.assertRaises(MediaPipelineError):
                normalize_wav_audio(workspace, audio, 0.8, audio_auth)



class OrchestratorTests(unittest.TestCase):
    def test_run_pipeline_integrates_f02_test_package_manifest_seal_and_validation(self):
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            workspace = manufacture_python_software(mission(), Path(temp))
            authorization = {
                "approved": True, "mission_id": "UF-PROJ-0001",
                "operation": "VERIFY_PYTHON_PRODUCT",
                "authorization_id": "ORCHESTRATOR-F02-AUTH",
            }
            with patch("runtime.isolated_acceptance.run_acceptance_suite", return_value=isolated_acceptance_pass()):
                receipt = run_product_pipeline(workspace, "VERIFY_PYTHON_PRODUCT", authorization)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["workspace_integrity"]["result"], "PASS")
            self.assertEqual(receipt["independent_validation"]["result"], "PASS")
            self.assertEqual(receipt["independent_validation"]["validator"], "UF-INDEPENDENT-READBACK-V1")
            self.assertGreaterEqual(receipt["independent_validation"]["checked_output_count"], 1)
            self.assertTrue((workspace / "evidence" / "independent-validation-report.json").is_file())
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertIn("artifacts/python-product.zip", manifest["artifact_hashes"])
            self.assertTrue(any(item.get("path") == "artifacts/python-product.zip" for item in manifest["artifacts"]))
            self.assertEqual(manifest["pipeline_executions"][-1]["operation"], "VERIFY_PYTHON_PRODUCT")
            self.assertTrue((workspace / "evidence" / "orchestrator-receipt.json").is_file())
            from runtime.independent_validation import validate_functional_evidence, IndependentValidationError
            functional_receipt_path = workspace / "evidence" / "python-pipeline-receipt.json"
            functional_receipt = json.loads(functional_receipt_path.read_text(encoding="utf-8"))
            with self.assertRaises(IndependentValidationError):
                validate_functional_evidence(
                    workspace, "UF-PROJ-0001", "RUN_AUTOMATION", authorization,
                    functional_receipt_path, functional_receipt,
                )

    def test_run_pipeline_preserves_f06_failure_without_publishing_dataset(self):
        from runtime.orchestrator import run_product_pipeline
        request = mission(
            mission_id="UF-PROJ-0061", title="Reject invalid data",
            objective="Prove dataset rejection is non-publishing",
            product_families=["F06"], knowledge_domains=["D01", "D08"],
        )
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = manufacture_data_knowledge(request, root / "workspaces")
            schema = {"type": "string"}
            (workspace / "schemas" / "record.schema.json").write_text(json.dumps(schema), encoding="utf-8")
            source = root / "records.json"
            source.write_text('[{"value":"object"}]', encoding="utf-8")
            authorization = {
                "approved": True, "mission_id": "UF-PROJ-0061",
                "operation": "INGEST_DATASET", "engine_ids": ["M09"],
                "authorization_id": "ORCHESTRATOR-F06-AUTH",
            }
            receipt = run_product_pipeline(workspace, "INGEST_DATASET", authorization, source)
            self.assertEqual(receipt["result"], "FAIL")
            self.assertEqual(receipt["functional_result"], "FAIL")
            self.assertEqual(receipt["workspace_integrity"]["result"], "PASS")
            self.assertEqual(receipt["independent_validation"]["result"], "PASS")
            self.assertFalse((workspace / "artifacts" / "records.json").exists())
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["pipeline_executions"][-1]["result"], "FAIL")
            self.assertFalse(manifest["execution_authorized"])



    def test_run_pipeline_integrates_f14_image_output_and_integrity_seal(self):
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            request = mission(
                mission_id="UF-PROJ-0015", title="Image transformation mission",
                objective="Flip a two-pixel PPM image horizontally",
                product_families=["F14"], knowledge_domains=["D07"],
            )
            workspace = manufacture_family_template(request, root / "workspaces")
            source = root / "pixels.ppm"
            header = b"P6\n2 1\n255\n"
            source.write_bytes(header + bytes([255, 0, 0, 0, 255, 0]))
            authorization = {
                "approved": True, "mission_id": "UF-PROJ-0015",
                "operation": "TRANSFORM_IMAGE", "engine_ids": ["M25"],
                "authorization_id": "ORCHESTRATOR-F14-AUTH",
            }
            receipt = run_product_pipeline(workspace, "TRANSFORM_IMAGE", authorization, source, "flip_horizontal")
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["workspace_integrity"]["result"], "PASS")
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertIn("artifacts/media/pixels-flip_horizontal.ppm", manifest["artifact_hashes"])
            self.assertTrue((workspace / "evidence" / "orchestrator-receipt.json").is_file())



class LanguagePipelineTests(unittest.TestCase):
    @staticmethod
    def _workspace(root):
        request = mission(
            mission_id="UF-PROJ-0007", title="UF arithmetic language",
            objective="Compile and evaluate restricted arithmetic expressions",
            product_families=["F07"], knowledge_domains=["D01", "D02"],
        )
        return manufacture_family_template(request, root)

    @staticmethod
    def _authorization():
        return {
            "approved": True, "mission_id": "UF-PROJ-0007",
            "operation": "COMPILE_EVALUATE_PROGRAM",
            "engine_ids": ["M22", "M23"], "authorization_id": "F07-TEST-AUTH",
        }

    def test_f07_toolchain_lexes_compiles_and_evaluates_expressions(self):
        from runtime.language_pipeline import compile_arithmetic_program
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            program = root / "program.json"
            program.write_text(json.dumps({
                "variables": {"base": 3},
                "expressions": ["base + 2 * 4", "(base ** 2) - 1"],
            }), encoding="utf-8")
            receipt = compile_arithmetic_program(workspace, program, self._authorization())
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["expression_count"], 2)
            artifact = json.loads((workspace / receipt["artifact"]["path"]).read_text(encoding="utf-8"))
            self.assertEqual([item["value"] for item in artifact["expressions"]], [11, 8])
            self.assertTrue(artifact["arbitrary_code_execution"] is False)
            self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256((workspace / receipt["artifact"]["path"]).read_bytes()).hexdigest())
            self.assertTrue((workspace / "evidence" / "language-pipeline-receipt.json").is_file())

    def test_f07_toolchain_rejects_calls_and_wrong_engine_scope(self):
        from runtime.language_pipeline import compile_arithmetic_program, LanguagePipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            program = root / "program.json"
            program.write_text(json.dumps({"variables": {}, "expressions": ["abs(2)"]}), encoding="utf-8")
            with self.assertRaises(LanguagePipelineError):
                compile_arithmetic_program(workspace, program, self._authorization())
            bad_auth = dict(self._authorization(), engine_ids=["M23"])
            program.write_text(json.dumps({"variables": {}, "expressions": ["2+2"]}), encoding="utf-8")
            with self.assertRaises(LanguagePipelineError):
                compile_arithmetic_program(workspace, program, bad_auth)

    def test_run_pipeline_integrates_f07_toolchain_and_seals_language_artifact(self):
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            program = root / "program.json"
            program.write_text(json.dumps({"variables": {"x": 5}, "expressions": ["x*3", "x**2"]}), encoding="utf-8")
            receipt = run_product_pipeline(workspace, "COMPILE_EVALUATE_PROGRAM", self._authorization(), program)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["workspace_integrity"]["result"], "PASS")
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertIn("artifacts/language/compiled-program.json", manifest["artifact_hashes"])



class SecurityPipelineTests(unittest.TestCase):
    @staticmethod
    def _workspace(root):
        request = mission(
            mission_id="UF-PROJ-0009", title="Static security scan",
            objective="Scan source for common dangerous primitives and leaked credentials",
            product_families=["F09"], knowledge_domains=["D01", "D03"],
        )
        return manufacture_family_template(request, root)

    @staticmethod
    def _authorization():
        return {
            "approved": True, "mission_id": "UF-PROJ-0009",
            "operation": "STATIC_SECURITY_SCAN", "engine_ids": ["M15"],
            "authorization_id": "F09-TEST-AUTH",
        }

    def test_f09_clean_source_produces_sarif_and_pass_receipt(self):
        from runtime.security_pipeline import scan_f09_workspace
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "source"
            source.mkdir()
            (source / "app.py").write_text("def add(left, right):\n    return left + right\n", encoding="utf-8")
            receipt = scan_f09_workspace(workspace, source, self._authorization())
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["finding_count"], 0)
            sarif_path = workspace / receipt["artifact"]["path"]
            sarif = json.loads(sarif_path.read_text(encoding="utf-8"))
            self.assertEqual(sarif["version"], "2.1.0")
            self.assertEqual(sarif["runs"][0]["results"], [])
            self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256(sarif_path.read_bytes()).hexdigest())
            self.assertTrue((workspace / "evidence" / "security-scan-receipt.json").is_file())

    def test_f09_detects_dynamic_execution_shell_and_redacted_secret(self):
        from runtime.security_pipeline import scan_f09_workspace
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "source"
            source.mkdir()
            (source / "danger.py").write_text(
                "import subprocess\n"
                "API_KEY = 'super-secret-value-123456'\n"
                "def unsafe(value):\n"
                "    eval(value)\n"
                "    subprocess.run(['echo', 'x'], shell=True)\n",
                encoding="utf-8",
            )
            receipt = scan_f09_workspace(workspace, source, self._authorization())
            self.assertEqual(receipt["result"], "REVIEW_REQUIRED")
            self.assertGreaterEqual(receipt["severity_counts"]["error"], 3)
            sarif_text = (workspace / receipt["artifact"]["path"]).read_text(encoding="utf-8")
            self.assertIn("UF001_DYNAMIC_EXECUTION", sarif_text)
            self.assertIn("UF002_SHELL_EXECUTION", sarif_text)
            self.assertIn("UF004_HARDCODED_SECRET", sarif_text)
            self.assertNotIn("super-secret-value-123456", sarif_text)
            self.assertFalse(receipt["risk_acceptance"])

    def test_f09_scan_rejects_wrong_authorization_and_symlinked_source_root(self):
        from runtime.security_pipeline import scan_f09_workspace, SecurityPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "source"
            source.mkdir()
            (source / "app.py").write_text("pass\n", encoding="utf-8")
            bad = dict(self._authorization(), engine_ids=["M14"])
            with self.assertRaises(SecurityPipelineError):
                scan_f09_workspace(workspace, source, bad)
            link = root / "source-link"
            link.symlink_to(source, target_is_directory=True)
            with self.assertRaises(SecurityPipelineError):
                scan_f09_workspace(workspace, link, self._authorization())

    def test_run_pipeline_preserves_f09_review_required_and_seals_sarif(self):
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "source"
            source.mkdir()
            (source / "unsafe.py").write_text("def run(x):\n    return eval(x)\n", encoding="utf-8")
            receipt = run_product_pipeline(workspace, "STATIC_SECURITY_SCAN", self._authorization(), source)
            self.assertEqual(receipt["result"], "REVIEW_REQUIRED")
            self.assertEqual(receipt["functional_result"], "REVIEW_REQUIRED")
            self.assertEqual(receipt["workspace_integrity"]["result"], "PASS")
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertIn("artifacts/security/scan-results.sarif", manifest["artifact_hashes"])
            self.assertEqual(manifest["pipeline_executions"][-1]["result"], "REVIEW_REQUIRED")
            self.assertFalse(manifest["execution_authorized"])
            self.assertTrue((workspace / "evidence" / "orchestrator-receipt.json").is_file())



class IntegrationPipelineTests(unittest.TestCase):
    @staticmethod
    def _workspace(root, mission_id="UF-PROJ-0012"):
        request = mission(
            mission_id=mission_id, title="Composite integration",
            objective="Resolve dependencies, verify interface versions and package components",
            product_families=["F12"], knowledge_domains=["D01", "D03"],
        )
        return manufacture_family_template(request, root)

    @staticmethod
    def _authorization(mission_id="UF-PROJ-0012"):
        return {
            "approved": True, "mission_id": mission_id,
            "operation": "INTEGRATE_COMPONENTS",
            "engine_ids": ["M03", "M11", "M16"],
            "authorization_id": "F12-TEST-AUTH",
        }

    @staticmethod
    def _specification():
        return {
            "components": [
                {"id": "db", "depends_on": [], "provides": {"storage": "1.0"}, "requires": {}},
                {"id": "api", "depends_on": ["db"], "provides": {"api": "2.0"}, "requires": {"storage": "1.0"}},
                {"id": "app", "depends_on": ["api"], "provides": {}, "requires": {"api": "2.0"}},
            ]
        }

    def test_f12_integrates_dependencies_interfaces_and_deterministic_package(self):
        import zipfile
        from runtime.integration_pipeline import integrate_components
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "components.json"
            source.write_text(json.dumps(self._specification()), encoding="utf-8")
            receipt = integrate_components(workspace, source, self._authorization())
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["dependency_order"], ["db", "api", "app"])
            self.assertEqual(receipt["interface_status"], "COMPATIBLE")
            artifact = workspace / receipt["artifact"]["path"]
            with zipfile.ZipFile(artifact) as package:
                self.assertEqual(sorted(package.namelist()), [
                    "components/api.json", "components/app.json", "components/db.json",
                    "integration-manifest.json",
                ])
                manifest = json.loads(package.read("integration-manifest.json"))
                self.assertEqual(manifest["dependency_order"], ["db", "api", "app"])
            self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256(artifact.read_bytes()).hexdigest())
            self.assertTrue((workspace / "evidence" / "integration-receipt.json").is_file())

    def test_f12_blocks_incompatible_interface_versions_without_package(self):
        from runtime.integration_pipeline import integrate_components
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            spec = self._specification()
            spec["components"][1]["requires"]["storage"] = "9.0"
            source = root / "components.json"
            source.write_text(json.dumps(spec), encoding="utf-8")
            receipt = integrate_components(workspace, source, self._authorization())
            self.assertEqual(receipt["result"], "FAIL")
            self.assertEqual(receipt["interface_status"], "BLOCKED")
            self.assertFalse(receipt["package_created"])
            self.assertFalse((workspace / "artifacts" / "integration" / "integration-bundle.zip").exists())
            self.assertTrue((workspace / "evidence" / "integration-receipt.json").is_file())

    def test_f12_rejects_cycle_duplicate_keys_and_wrong_engine_scope(self):
        from runtime.integration_pipeline import integrate_components, IntegrationPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "components.json"
            cycle = {"components": [
                {"id": "a", "depends_on": ["b"]},
                {"id": "b", "depends_on": ["a"]},
            ]}
            source.write_text(json.dumps(cycle), encoding="utf-8")
            with self.assertRaises(IntegrationPipelineError):
                integrate_components(workspace, source, self._authorization())
            source.write_text('{"components":[],"components":[]}', encoding="utf-8")
            with self.assertRaises(IntegrationPipelineError):
                integrate_components(workspace, source, self._authorization())
            source.write_text(json.dumps(self._specification()), encoding="utf-8")
            bad_auth = dict(self._authorization(), engine_ids=["M03", "M11"])
            with self.assertRaises(IntegrationPipelineError):
                integrate_components(workspace, source, bad_auth)

    def test_run_pipeline_orchestrates_f12_package_manifest_and_integrity_seal(self):
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "components.json"
            source.write_text(json.dumps(self._specification()), encoding="utf-8")
            receipt = run_product_pipeline(workspace, "INTEGRATE_COMPONENTS", self._authorization(), source)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["workspace_integrity"]["result"], "PASS")
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertIn("artifacts/integration/integration-bundle.zip", manifest["artifact_hashes"])
            self.assertEqual(manifest["pipeline_executions"][-1]["operation"], "INTEGRATE_COMPONENTS")



class AgentPipelineTests(unittest.TestCase):
    @staticmethod
    def _workspace(root):
        request = mission(
            mission_id="UF-PROJ-0004", title="Deterministic agent workflow",
            objective="Run a policy-governed multi-step workflow over built-in UF tools",
            product_families=["F04"], knowledge_domains=["D01", "D04", "D06"],
        )
        return manufacture_family_template(request, root)

    @staticmethod
    def _authorization():
        return {
            "approved": True, "mission_id": "UF-PROJ-0004",
            "operation": "RUN_AGENT_WORKFLOW",
            "engine_ids": ["M03", "M07", "M23"],
            "authorization_id": "F04-TEST-AUTH",
        }

    @staticmethod
    def _workflow():
        return {
            "tool_allowlist": ["math.evaluate"],
            "denied_tools": [],
            "steps": [
                {"id": "first", "tool": "math.evaluate", "input": {"expression": "2 + 3", "variables": {}}},
                {"id": "second", "tool": "math.evaluate", "depends_on": ["first"],
                 "input": {"expression": "x * 4", "variables": {"x": {"$ref": "first.result_value"}}}},
            ],
        }

    def test_f04_agent_executes_policy_approved_builtin_tools_and_resolves_refs(self):
        from runtime.agent_pipeline import run_agent_workflow
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            spec = root / "workflow.json"
            spec.write_text(json.dumps(self._workflow()), encoding="utf-8")
            receipt = run_agent_workflow(workspace, spec, self._authorization())
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["dependency_order"], ["first", "second"])
            self.assertEqual(receipt["steps_executed"], 2)
            self.assertEqual(receipt["outputs"]["first"]["result_value"], 5)
            self.assertEqual(receipt["outputs"]["second"]["result_value"], 20)
            self.assertEqual(receipt["tool_invocation_boundary"], "BUILT_IN_UF_ENGINES_ONLY")
            self.assertEqual(receipt["artifact"]["path"], "artifacts/agent/agent-run.json")
            self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256((workspace / receipt["artifact"]["path"]).read_bytes()).hexdigest())
            self.assertTrue((workspace / "evidence" / "agent-run-receipt.json").is_file())

    def test_f04_agent_m07_default_deny_blocks_all_steps(self):
        from runtime.agent_pipeline import run_agent_workflow
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            workflow = self._workflow()
            workflow["denied_tools"] = ["math.evaluate"]
            spec = root / "workflow.json"
            spec.write_text(json.dumps(workflow), encoding="utf-8")
            receipt = run_agent_workflow(workspace, spec, self._authorization())
            self.assertEqual(receipt["result"], "BLOCKED")
            self.assertEqual(receipt["steps_executed"], 0)
            self.assertTrue(all(item["decision"] == "DENY" for item in receipt["policy_decisions"]))
            self.assertFalse((workspace / "artifacts" / "agent" / "agent-run.json").exists())

    def test_f04_agent_rejects_undeclared_dependency_reference_and_external_tool(self):
        from runtime.agent_pipeline import run_agent_workflow, AgentPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            spec = root / "workflow.json"
            workflow = self._workflow()
            workflow["steps"][1]["depends_on"] = []
            spec.write_text(json.dumps(workflow), encoding="utf-8")
            with self.assertRaises(AgentPipelineError):
                run_agent_workflow(workspace, spec, self._authorization())
            workflow = self._workflow()
            workflow["tool_allowlist"] = ["shell.exec"]
            workflow["steps"][0]["tool"] = "shell.exec"
            spec.write_text(json.dumps(workflow), encoding="utf-8")
            with self.assertRaises(AgentPipelineError):
                run_agent_workflow(workspace, spec, self._authorization())

    def test_f04_agent_rejects_wrong_engine_authorization(self):
        from runtime.agent_pipeline import run_agent_workflow, AgentPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            spec = root / "workflow.json"
            spec.write_text(json.dumps(self._workflow()), encoding="utf-8")
            bad = dict(self._authorization(), engine_ids=["M03", "M23"])
            with self.assertRaises(AgentPipelineError):
                run_agent_workflow(workspace, spec, bad)

    def test_run_pipeline_orchestrates_f04_agent_and_seals_run_artifact(self):
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            spec = root / "workflow.json"
            spec.write_text(json.dumps(self._workflow()), encoding="utf-8")
            receipt = run_product_pipeline(workspace, "RUN_AGENT_WORKFLOW", self._authorization(), spec)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["workspace_integrity"]["result"], "PASS")
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertIn("artifacts/agent/agent-run.json", manifest["artifact_hashes"])
            self.assertEqual(manifest["pipeline_executions"][-1]["operation"], "RUN_AGENT_WORKFLOW")



class ChatbotPipelineTests(unittest.TestCase):
    @staticmethod
    def _workspace(root):
        request = mission(
            mission_id="UF-PROJ-0005", title="Deterministic support chatbot",
            objective="Answer configured support intents and collect required slots",
            product_families=["F05"], knowledge_domains=["D01", "D06", "D07"],
        )
        return manufacture_family_template(request, root)

    @staticmethod
    def _authorization():
        return {
            "approved": True, "mission_id": "UF-PROJ-0005",
            "operation": "RUN_CHAT_SESSION", "engine_ids": ["M07"],
            "authorization_id": "F05-TEST-AUTH",
        }

    @staticmethod
    def _conversation():
        return {
            "bot": {
                "fallback_response": "I could not match that request.",
                "tool_allowlist": ["chat.respond"],
                "denied_tools": [],
                "intents": [{
                    "id": "greeting", "phrases": ["hello", "good morning"],
                    "response": "Hello {name}.",
                    "required_slots": ["name"],
                    "slot_prompts": {"name": "What is your name?"},
                }],
            },
            "messages": [
                {"text": "hello"},
                {"text": "hello", "slots": {"name": "Ada"}},
                {"text": "weather please"},
            ],
        }

    def test_f05_chatbot_matches_intents_collects_slots_and_returns_fallback(self):
        from runtime.chatbot_pipeline import run_chat_session
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            conversation = root / "conversation.json"
            conversation.write_text(json.dumps(self._conversation()), encoding="utf-8")
            receipt = run_chat_session(workspace, conversation, self._authorization())
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["transcript"][0]["intent_status"], "SLOT_REQUIRED")
            self.assertEqual(receipt["transcript"][0]["response"], "What is your name?")
            self.assertEqual(receipt["transcript"][1]["response"], "Hello Ada.")
            self.assertEqual(receipt["transcript"][2]["intent_status"], "NO_MATCH")
            self.assertEqual(receipt["transcript"][2]["response"], "I could not match that request.")
            artifact = workspace / receipt["artifact"]["path"]
            self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256(artifact.read_bytes()).hexdigest())
            self.assertTrue((workspace / "evidence" / "chat-session-receipt.json").is_file())

    def test_f05_m07_default_deny_blocks_chat_response_tool(self):
        from runtime.chatbot_pipeline import run_chat_session
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            data = self._conversation()
            data["bot"]["denied_tools"] = ["chat.respond"]
            conversation = root / "conversation.json"
            conversation.write_text(json.dumps(data), encoding="utf-8")
            receipt = run_chat_session(workspace, conversation, self._authorization())
            self.assertEqual(receipt["result"], "BLOCKED")
            self.assertEqual(receipt["messages_processed"], 0)
            self.assertFalse((workspace / "artifacts" / "chatbot" / "session.json").exists())

    def test_f05_rejects_template_slot_mismatch_and_wrong_authorization(self):
        from runtime.chatbot_pipeline import run_chat_session, ChatbotPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            conversation = root / "conversation.json"
            data = self._conversation()
            data["bot"]["intents"][0]["required_slots"] = []
            conversation.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ChatbotPipelineError):
                run_chat_session(workspace, conversation, self._authorization())
            conversation.write_text(json.dumps(self._conversation()), encoding="utf-8")
            bad = dict(self._authorization(), engine_ids=["M07", "M23"])
            with self.assertRaises(ChatbotPipelineError):
                run_chat_session(workspace, conversation, bad)

    def test_run_pipeline_orchestrates_f05_chatbot_and_seals_session_artifact(self):
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            conversation = root / "conversation.json"
            conversation.write_text(json.dumps(self._conversation()), encoding="utf-8")
            receipt = run_product_pipeline(workspace, "RUN_CHAT_SESSION", self._authorization(), conversation)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["workspace_integrity"]["result"], "PASS")
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertIn("artifacts/chatbot/session.json", manifest["artifact_hashes"])
            self.assertEqual(manifest["pipeline_executions"][-1]["operation"], "RUN_CHAT_SESSION")



class DocumentPipelineTests(unittest.TestCase):
    @staticmethod
    def _workspace(root):
        request = mission(
            mission_id="UF-PROJ-0010", title="Technical report",
            objective="Render a structured, cited technical document",
            product_families=["F10"], knowledge_domains=["D06", "D07", "D08"],
        )
        return manufacture_family_template(request, root)

    @staticmethod
    def _authorization():
        return {
            "approved": True, "mission_id": "UF-PROJ-0010",
            "operation": "RENDER_DOCUMENT", "engine_ids": ["M09", "M16"],
            "authorization_id": "F10-TEST-AUTH",
        }

    @staticmethod
    def _specification():
        return {
            "title": "Report <draft> & review",
            "language": "en",
            "sections": [
                {
                    "id": "overview",
                    "heading": "Overview & scope",
                    "body": "A bounded document pipeline.\n\n- Validate source references\n- Escape unsafe HTML",
                    "citations": ["SRC1"],
                },
                {
                    "id": "conclusion",
                    "heading": "Conclusion",
                    "body": "The pipeline produced an artifact.",
                    "citations": [],
                },
            ],
            "sources": [
                {"id": "SRC1", "title": "Technical & security reference", "uri": "https://example.org/reference"}
            ],
        }

    def test_f10_renders_cited_markdown_html_and_reproducible_package(self):
        import zipfile
        from runtime.document_pipeline import render_document
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "document.json"
            source.write_text(json.dumps(self._specification()), encoding="utf-8")
            receipt = render_document(workspace, source, self._authorization())
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["section_count"], 2)
            self.assertEqual(receipt["source_count"], 1)
            html_doc = (workspace / "artifacts" / "document" / "document.html").read_text(encoding="utf-8")
            self.assertIn("&lt;draft&gt;", html_doc)
            self.assertIn("&amp; review", html_doc)
            self.assertNotIn("<script>", html_doc)
            with zipfile.ZipFile(workspace / receipt["artifact"]["path"]) as package:
                self.assertEqual(sorted(package.namelist()), [
                    "document-manifest.json", "document.html", "document.md", "sources.json",
                ])
                package_html = package.read("document.html").decode("utf-8")
                self.assertEqual(package_html, html_doc)
            for item in receipt["outputs"].values():
                self.assertEqual(item["sha256"], hashlib.sha256((workspace / item["path"]).read_bytes()).hexdigest())
            self.assertTrue((workspace / "evidence" / "document-render-receipt.json").is_file())

    def test_f10_rejects_unresolved_citations_before_publication(self):
        from runtime.document_pipeline import render_document, DocumentPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            spec = self._specification()
            spec["sections"][0]["citations"] = ["MISSING"]
            source = root / "document.json"
            source.write_text(json.dumps(spec), encoding="utf-8")
            with self.assertRaises(DocumentPipelineError):
                render_document(workspace, source, self._authorization())
            self.assertFalse((workspace / "artifacts" / "document" / "document-package.zip").exists())

    def test_f10_rejects_bad_uri_duplicate_keys_and_wrong_engine_scope(self):
        from runtime.document_pipeline import render_document, DocumentPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "document.json"
            spec = self._specification()
            spec["sources"][0]["uri"] = "file:///etc/passwd"
            source.write_text(json.dumps(spec), encoding="utf-8")
            with self.assertRaises(DocumentPipelineError):
                render_document(workspace, source, self._authorization())
            spec = self._specification()
            spec["sources"][0]["uri"] = "https://user:secret@example.org/reference"
            source.write_text(json.dumps(spec), encoding="utf-8")
            with self.assertRaises(DocumentPipelineError):
                render_document(workspace, source, self._authorization())
            source.write_text('{"title":"x","title":"y"}', encoding="utf-8")
            with self.assertRaises(DocumentPipelineError):
                render_document(workspace, source, self._authorization())
            source.write_text(json.dumps(self._specification()), encoding="utf-8")
            bad = dict(self._authorization(), engine_ids=["M09"])
            with self.assertRaises(DocumentPipelineError):
                render_document(workspace, source, bad)

    def test_run_pipeline_orchestrates_f10_document_package_and_seals_outputs(self):
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "document.json"
            source.write_text(json.dumps(self._specification()), encoding="utf-8")
            receipt = run_product_pipeline(workspace, "RENDER_DOCUMENT", self._authorization(), source)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["workspace_integrity"]["result"], "PASS")
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertIn("artifacts/document/document-package.zip", manifest["artifact_hashes"])
            self.assertEqual(manifest["pipeline_executions"][-1]["operation"], "RENDER_DOCUMENT")



class InfrastructurePipelineTests(unittest.TestCase):
    @staticmethod
    def _workspace(root):
        request = mission(
            mission_id="UF-PROJ-0008", title="Container infrastructure topology",
            objective="Generate a digest-pinned service topology within declared budgets",
            product_families=["F08"], knowledge_domains=["D01", "D03"],
        )
        return manufacture_family_template(request, root)

    @staticmethod
    def _authorization():
        return {
            "approved": True, "mission_id": "UF-PROJ-0008",
            "operation": "BUILD_CONTAINER_TOPOLOGY",
            "engine_ids": ["M03", "M11", "M15", "M16"],
            "authorization_id": "F08-TEST-AUTH",
        }

    @staticmethod
    def _specification():
        digest_a = "a" * 64
        digest_b = "b" * 64
        return {
            "budgets": {"cpu_millicores": 2000, "memory_mb": 2048},
            "services": [
                {
                    "id": "db", "image": f"registry.example/postgres@sha256:{digest_a}",
                    "depends_on": [], "ports": ["5432:5432"],
                    "cpu_millicores": 500, "memory_mb": 512,
                    "provides": {"db.tcp": "1.0"}, "requires": {},
                },
                {
                    "id": "api", "image": f"registry.example/api@sha256:{digest_b}",
                    "depends_on": ["db"], "ports": ["8080:8080"],
                    "cpu_millicores": 750, "memory_mb": 768,
                    "provides": {"http.api": "2.0"}, "requires": {"db.tcp": "1.0"},
                },
            ],
        }

    def test_f08_builds_digest_pinned_compose_topology_and_package(self):
        import zipfile
        from runtime.infrastructure_pipeline import build_container_topology
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "topology.json"
            source.write_text(json.dumps(self._specification()), encoding="utf-8")
            receipt = build_container_topology(workspace, source, self._authorization())
            self.assertEqual(receipt["result"], "REVIEW_REQUIRED")
            self.assertEqual(receipt["dependency_order"], ["db", "api"])
            self.assertEqual(receipt["interface_status"], "COMPATIBLE")
            self.assertEqual(receipt["resource_totals"], {"cpu_millicores": 1250, "memory_mb": 1280})
            compose = (workspace / "artifacts" / "infrastructure" / "compose.yaml").read_text(encoding="utf-8")
            self.assertIn("registry.example/postgres@sha256:" + "a" * 64, compose)
            self.assertIn("cpus: \"0.5\"", compose)
            self.assertIn("memory: \"512M\"", compose)
            package_path = workspace / receipt["artifact"]["path"]
            with zipfile.ZipFile(package_path) as package:
                self.assertEqual(sorted(package.namelist()), ["compose.yaml", "threat-screen.json", "topology.json"])
            self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256(package_path.read_bytes()).hexdigest())
            self.assertFalse(receipt["deployment_performed"])
            self.assertTrue((workspace / "evidence" / "infrastructure-receipt.json").is_file())

    def test_f08_blocks_interface_mismatch_without_publishing_compose(self):
        from runtime.infrastructure_pipeline import build_container_topology
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            spec = self._specification()
            spec["services"][1]["requires"]["db.tcp"] = "9.0"
            source = root / "topology.json"
            source.write_text(json.dumps(spec), encoding="utf-8")
            receipt = build_container_topology(workspace, source, self._authorization())
            self.assertEqual(receipt["result"], "FAIL")
            self.assertEqual(receipt["interface_status"], "BLOCKED")
            self.assertFalse(receipt["package_created"])
            self.assertFalse((workspace / "artifacts" / "infrastructure" / "compose.yaml").exists())

    def test_f08_rejects_unpinned_images_port_collisions_and_resource_overrun(self):
        from runtime.infrastructure_pipeline import build_container_topology, InfrastructurePipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "topology.json"
            spec = self._specification()
            spec["services"][0]["image"] = "postgres:latest"
            source.write_text(json.dumps(spec), encoding="utf-8")
            with self.assertRaises(InfrastructurePipelineError):
                build_container_topology(workspace, source, self._authorization())
            spec = self._specification()
            spec["services"][1]["ports"] = ["5432:8080"]
            source.write_text(json.dumps(spec), encoding="utf-8")
            with self.assertRaises(InfrastructurePipelineError):
                build_container_topology(workspace, source, self._authorization())
            spec = self._specification()
            spec["budgets"]["cpu_millicores"] = 1000
            source.write_text(json.dumps(spec), encoding="utf-8")
            with self.assertRaises(InfrastructurePipelineError):
                build_container_topology(workspace, source, self._authorization())

    def test_f08_rejects_wrong_engine_scope_and_run_pipeline_seals_outputs(self):
        from runtime.infrastructure_pipeline import build_container_topology, InfrastructurePipelineError
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "topology.json"
            source.write_text(json.dumps(self._specification()), encoding="utf-8")
            bad_auth = dict(self._authorization(), engine_ids=["M03", "M11", "M16"])
            with self.assertRaises(InfrastructurePipelineError):
                build_container_topology(workspace, source, bad_auth)
            receipt = run_product_pipeline(workspace, "BUILD_CONTAINER_TOPOLOGY", self._authorization(), source)
            self.assertEqual(receipt["result"], "REVIEW_REQUIRED")
            self.assertEqual(receipt["workspace_integrity"]["result"], "PASS")
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertIn("artifacts/infrastructure/infrastructure-package.zip", manifest["artifact_hashes"])



class HardwarePipelineTests(unittest.TestCase):
    @staticmethod
    def _workspace(root):
        request = mission(
            mission_id="UF-PROJ-0013", title="Embedded controller BOM",
            objective="Build and cost a dependency-aware hardware bill of materials",
            product_families=["F13"], knowledge_domains=["D02", "D03", "D05"],
        )
        return manufacture_family_template(request, root)

    @staticmethod
    def _authorization():
        return {
            "approved": True, "mission_id": "UF-PROJ-0013",
            "operation": "CREATE_HARDWARE_BOM",
            "engine_ids": ["M03", "M11", "M15", "M16"],
            "authorization_id": "F13-TEST-AUTH",
        }

    @staticmethod
    def _specification():
        return {
            "product": {"name": "Embedded controller", "revision": "A1"},
            "budget_usd": "100.00",
            "components": [
                {
                    "reference": "U1", "part_number": "MCU-100", "manufacturer": "Acme",
                    "description": "Controller IC", "quantity": 1, "unit_cost_usd": "5.5000",
                    "lead_time_days": 30, "depends_on": [],
                    "provides": {"i2c": "3.0"}, "requires": {},
                },
                {
                    "reference": "J1", "part_number": "=HYPERLINK(\"https://bad.example\")", "manufacturer": "PartsCo",
                    "description": "I2C connector", "quantity": 2, "unit_cost_usd": "2.2500",
                    "lead_time_days": 14, "depends_on": ["U1"],
                    "provides": {}, "requires": {"i2c": "3.0"},
                },
            ],
        }

    def test_f13_calculates_bom_build_order_and_safe_csv_package(self):
        import zipfile
        from runtime.hardware_pipeline import create_hardware_bom
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "bom.json"
            source.write_text(json.dumps(self._specification()), encoding="utf-8")
            receipt = create_hardware_bom(workspace, source, self._authorization())
            self.assertEqual(receipt["result"], "REVIEW_REQUIRED")
            self.assertEqual(receipt["assembly_order"], ["U1", "J1"])
            self.assertEqual(receipt["total_cost_usd"], "10.00")
            self.assertEqual(receipt["budget_remaining_usd"], "90.00")
            csv_text = (workspace / "artifacts" / "hardware" / "bom.csv").read_text(encoding="utf-8")
            self.assertIn("'=HYPERLINK", csv_text)
            package_path = workspace / receipt["artifact"]["path"]
            with zipfile.ZipFile(package_path) as package:
                self.assertEqual(sorted(package.namelist()), ["bom.csv", "bom.json", "supply-chain-screen.json"])
                bom = json.loads(package.read("bom.json"))
                self.assertEqual(bom["total_cost_usd"], "10.00")
                self.assertEqual(bom["currency"], "USD")
            self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256(package_path.read_bytes()).hexdigest())
            self.assertFalse(receipt["physical_manufacturing_performed"])
            self.assertTrue((workspace / "evidence" / "hardware-bom-receipt.json").is_file())

    def test_f13_blocks_interface_mismatch_and_budget_overrun(self):
        from runtime.hardware_pipeline import create_hardware_bom, HardwarePipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "bom.json"
            spec = self._specification()
            spec["components"][1]["requires"]["i2c"] = "9.0"
            source.write_text(json.dumps(spec), encoding="utf-8")
            receipt = create_hardware_bom(workspace, source, self._authorization())
            self.assertEqual(receipt["result"], "FAIL")
            self.assertFalse(receipt["package_created"])
            self.assertFalse((workspace / "artifacts" / "hardware" / "bom-package.zip").exists())
            spec = self._specification()
            spec["budget_usd"] = "5.00"
            source.write_text(json.dumps(spec), encoding="utf-8")
            with self.assertRaises(HardwarePipelineError):
                create_hardware_bom(workspace, source, self._authorization())

    def test_f13_rejects_dependency_cycle_duplicate_keys_and_wrong_authorization(self):
        from runtime.hardware_pipeline import create_hardware_bom, HardwarePipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "bom.json"
            spec = self._specification()
            spec["components"][0]["depends_on"] = ["J1"]
            source.write_text(json.dumps(spec), encoding="utf-8")
            with self.assertRaises(HardwarePipelineError):
                create_hardware_bom(workspace, source, self._authorization())
            source.write_text('{"product":{},"product":{},"budget_usd":1,"components":[]}', encoding="utf-8")
            with self.assertRaises(HardwarePipelineError):
                create_hardware_bom(workspace, source, self._authorization())
            source.write_text(json.dumps(self._specification()), encoding="utf-8")
            bad_auth = dict(self._authorization(), engine_ids=["M03", "M11", "M16"])
            with self.assertRaises(HardwarePipelineError):
                create_hardware_bom(workspace, source, bad_auth)

    def test_run_pipeline_orchestrates_f13_bom_and_seals_artifacts(self):
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "bom.json"
            source.write_text(json.dumps(self._specification()), encoding="utf-8")
            receipt = run_product_pipeline(workspace, "CREATE_HARDWARE_BOM", self._authorization(), source)
            self.assertEqual(receipt["result"], "REVIEW_REQUIRED")
            self.assertEqual(receipt["workspace_integrity"]["result"], "PASS")
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertIn("artifacts/hardware/bom-package.zip", manifest["artifact_hashes"])



class AutomationPipelineTests(unittest.TestCase):
    @staticmethod
    def _workspace(root):
        request = mission(
            mission_id="UF-PROJ-0011", title="Event-driven automation",
            objective="Process an approved event through a bounded automation DAG",
            product_families=["F11"], knowledge_domains=["D01", "D03"],
        )
        return manufacture_family_template(request, root)

    @staticmethod
    def _authorization():
        return {
            "approved": True, "mission_id": "UF-PROJ-0011",
            "operation": "RUN_AUTOMATION",
            "engine_ids": ["M03", "M07", "M18", "M23"],
            "authorization_id": "F11-TEST-AUTH",
        }

    @staticmethod
    def _workflow(event_id="evt-001"):
        return {
            "event": {
                "event_id": event_id,
                "event_type": "dataset.ready",
                "payload": {
                    "status": "ready",
                    "events": [
                        {"name": "ingested", "severity": "INFO"},
                        {"name": "ingested", "severity": "INFO"},
                        {"name": "rejected", "severity": "ERROR"},
                    ],
                },
            },
            "tool_allowlist": ["automation.aggregate_events", "automation.evaluate_math"],
            "denied_tools": [],
            "rules": [{
                "id": "aggregate-ready-dataset",
                "event_type": "dataset.ready",
                "conditions": [{"path": "payload.status", "equals": "ready"}],
                "steps": [
                    {
                        "id": "aggregate", "tool": "automation.aggregate_events",
                        "input": {"events": {"$event": "payload.events"}},
                    },
                    {
                        "id": "calculate", "tool": "automation.evaluate_math",
                        "depends_on": ["aggregate"],
                        "input": {
                            "expression": "count + 5",
                            "variables": {"count": {"$ref": "aggregate.event_count"}},
                        },
                    },
                ],
            }],
        }

    def test_f11_event_automation_executes_dag_and_records_idempotency(self):
        from runtime.automation_pipeline import run_automation
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "automation.json"
            source.write_text(json.dumps(self._workflow()), encoding="utf-8")
            receipt = run_automation(workspace, source, self._authorization())
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["dependency_order"], ["aggregate", "calculate"])
            self.assertEqual(receipt["outputs"]["aggregate"]["event_count"], 3)
            self.assertEqual(receipt["outputs"]["calculate"]["result_value"], 8)
            ledger = json.loads((workspace / "state" / "automation-event-ledger.json").read_text(encoding="utf-8"))
            self.assertIn("evt-001", ledger["processed_events"])
            duplicate = run_automation(workspace, source, self._authorization())
            self.assertEqual(duplicate["result"], "DUPLICATE_SKIPPED")
            self.assertEqual(duplicate["steps_executed"], 0)

    def test_f11_m07_default_deny_allows_policy_repair_then_retry(self):
        from runtime.automation_pipeline import run_automation
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "automation.json"
            workflow = self._workflow()
            workflow["denied_tools"] = ["automation.aggregate_events"]
            source.write_text(json.dumps(workflow), encoding="utf-8")
            blocked = run_automation(workspace, source, self._authorization())
            self.assertEqual(blocked["result"], "BLOCKED")
            self.assertFalse((workspace / "state" / "automation-event-ledger.json").exists())
            workflow["denied_tools"] = []
            source.write_text(json.dumps(workflow), encoding="utf-8")
            passed = run_automation(workspace, source, self._authorization())
            self.assertEqual(passed["result"], "PASS")
            self.assertEqual(passed["steps_executed"], 2)

    def test_f11_orchestrated_duplicate_event_is_a_successful_noop_not_failure(self):
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "automation.json"
            source.write_text(json.dumps(self._workflow("evt-replay")), encoding="utf-8")
            first = run_product_pipeline(workspace, "RUN_AUTOMATION", self._authorization(), source)
            second = run_product_pipeline(workspace, "RUN_AUTOMATION", self._authorization(), source)
            self.assertEqual(first["result"], "PASS")
            self.assertEqual(second["result"], "DUPLICATE_SKIPPED")
            self.assertEqual(second["functional_result"], "DUPLICATE_SKIPPED")
            self.assertEqual(second["workspace_integrity"]["result"], "PASS")
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["pipeline_executions"][-1]["result"], "DUPLICATE_SKIPPED")
    def test_independent_validator_rejects_tampered_output_and_receipt(self):
        from runtime.software_pipeline import verify_python_workspace
        from runtime.independent_validation import validate_functional_evidence, IndependentValidationError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = manufacture_python_software(mission(), root / "workspaces")
            authorization = {
                "approved": True, "mission_id": "UF-PROJ-0001",
                "operation": "VERIFY_PYTHON_PRODUCT", "authorization_id": "READBACK-TEST-AUTH",
            }
            with patch("runtime.isolated_acceptance.run_acceptance_suite", return_value=isolated_acceptance_pass()):
                receipt = verify_python_workspace(workspace, authorization)
            evidence = workspace / "evidence" / "python-pipeline-receipt.json"
            report = validate_functional_evidence(workspace, "UF-PROJ-0001", "VERIFY_PYTHON_PRODUCT", authorization, evidence, receipt)
            self.assertEqual(report["result"], "PASS")
            package = workspace / receipt["artifact"]["path"]
            package.write_bytes(package.read_bytes() + b"tamper")
            with self.assertRaises(IndependentValidationError):
                validate_functional_evidence(workspace, "UF-PROJ-0001", "VERIFY_PYTHON_PRODUCT", authorization, evidence, receipt)
            package.write_bytes(b"restore")
            saved = json.loads(evidence.read_text(encoding="utf-8"))
            saved["result"] = "PASS_WITH_TAMPER"
            evidence.write_text(json.dumps(saved), encoding="utf-8")
            with self.assertRaises(IndependentValidationError):
                validate_functional_evidence(workspace, "UF-PROJ-0001", "VERIFY_PYTHON_PRODUCT", authorization, evidence, receipt)

    def test_f11_rejects_no_rule_match_wrong_engine_scope_and_duplicate_keys(self):
        from runtime.automation_pipeline import run_automation, AutomationPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "automation.json"
            workflow = self._workflow()
            workflow["event"]["payload"]["status"] = "pending"
            source.write_text(json.dumps(workflow), encoding="utf-8")
            with self.assertRaises(AutomationPipelineError):
                run_automation(workspace, source, self._authorization())
            workflow = self._workflow()
            source.write_text(json.dumps(workflow), encoding="utf-8")
            bad_auth = dict(self._authorization(), engine_ids=["M03", "M07", "M18"])
            with self.assertRaises(AutomationPipelineError):
                run_automation(workspace, source, bad_auth)
            source.write_text('{"event":{},"event":{}}', encoding="utf-8")
            with self.assertRaises(AutomationPipelineError):
                run_automation(workspace, source, self._authorization())

    def test_run_pipeline_orchestrates_f11_event_automation_and_seals_ledger(self):
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "automation.json"
            source.write_text(json.dumps(self._workflow("evt-orchestrated")), encoding="utf-8")
            receipt = run_product_pipeline(workspace, "RUN_AUTOMATION", self._authorization(), source)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["workspace_integrity"]["result"], "PASS")
            self.assertTrue((workspace / "state" / "automation-event-ledger.json").is_file())
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertIn("artifacts/automation/execution-run.json", manifest["artifact_hashes"])
            self.assertIn("state/automation-event-ledger.json", manifest["artifact_hashes"])



class OSPipelineTests(unittest.TestCase):
    @staticmethod
    def _workspace(root):
        request = mission(
            mission_id="UF-PROJ-0001", title="Linux initramfs build",
            objective="Construct and verify a reproducible newc initramfs",
            product_families=["F01"], knowledge_domains=["D01", "D03"],
        )
        return manufacture_family_template(request, root)

    @staticmethod
    def _authorization():
        return {
            "approved": True, "mission_id": "UF-PROJ-0001",
            "operation": "BUILD_INITRAMFS",
            "engine_ids": ["M05", "M16"],
            "authorization_id": "F01-TEST-AUTH",
        }

    @staticmethod
    def _rootfs(path):
        (path / "bin").mkdir(parents=True)
        (path / "etc").mkdir()
        (path / "init").write_text("#!/bin/sh\n echo booted\n", encoding="utf-8")
        (path / "bin" / "sh").write_bytes(b"\x7fELF" + b"\x00" * 32)
        (path / "bin" / "sh").chmod(0o755)
        (path / "bin" / "busybox").write_bytes(b"\x7fELF" + b"\x00" * 32)
        (path / "etc" / "hostname").write_text("uf-test\n", encoding="utf-8")

    def test_f01_builds_reproducible_newc_initramfs_and_package(self):
        import zipfile
        from runtime.os_pipeline import build_linux_initramfs, _parse_newc
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            rootfs = root / "rootfs"
            rootfs.mkdir()
            self._rootfs(rootfs)
            receipt = build_linux_initramfs(workspace, rootfs, self._authorization())
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["format"], "newc (070701)")
            archive_path = workspace / "artifacts" / "os" / "initramfs.cpio"
            archive = archive_path.read_bytes()
            self.assertTrue(archive.startswith(b"070701"))
            entries = _parse_newc(archive)
            self.assertEqual({item["path"] for item in entries}, {"bin", "etc", "init", "bin/sh", "bin/busybox", "etc/hostname"})
            init_record = next(item for item in entries if item["path"] == "init")
            self.assertTrue(init_record["mode"] & 0o111)
            self.assertFalse(receipt["bootability_verified"])
            package_path = workspace / receipt["artifact"]["path"]
            with zipfile.ZipFile(package_path) as package:
                self.assertEqual(sorted(package.namelist()), ["initramfs-manifest.json", "initramfs.cpio"])
                self.assertEqual(package.read("initramfs.cpio"), archive)
            self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256(package_path.read_bytes()).hexdigest())
            self.assertTrue((workspace / "evidence" / "os-initramfs-receipt.json").is_file())

    def test_f01_initramfs_is_reproducible_for_same_rootfs(self):
        from runtime.os_pipeline import build_linux_initramfs
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            rootfs = root / "rootfs"
            rootfs.mkdir()
            self._rootfs(rootfs)
            one = build_linux_initramfs(workspace, rootfs, self._authorization())
            archive_one = (workspace / "artifacts" / "os" / "initramfs.cpio").read_bytes()
            two = build_linux_initramfs(workspace, rootfs, self._authorization())
            archive_two = (workspace / "artifacts" / "os" / "initramfs.cpio").read_bytes()
            self.assertEqual(one["archive_sha256"], two["archive_sha256"])
            self.assertEqual(archive_one, archive_two)

    def test_f01_rejects_missing_init_symlink_and_wrong_scope(self):
        from runtime.os_pipeline import build_linux_initramfs, OSPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            rootfs = root / "rootfs"
            rootfs.mkdir()
            (rootfs / "etc").mkdir()
            (rootfs / "etc" / "hostname").write_text("missing init", encoding="utf-8")
            with self.assertRaises(OSPipelineError):
                build_linux_initramfs(workspace, rootfs, self._authorization())
            (rootfs / "init").write_text("#!/bin/sh\ntrue\n", encoding="utf-8")
            outside = root / "outside"
            outside.write_text("unsafe", encoding="utf-8")
            (rootfs / "unsafe-link").symlink_to(outside)
            with self.assertRaises(OSPipelineError):
                build_linux_initramfs(workspace, rootfs, self._authorization())
            clean = root / "clean"
            clean.mkdir()
            (clean / "init").write_text("#!/bin/sh\\ntrue\\n", encoding="utf-8")
            bad_auth = dict(self._authorization(), engine_ids=["M16"])
            with self.assertRaises(OSPipelineError):
                build_linux_initramfs(workspace, clean, bad_auth)

    def test_f01_rejects_script_init_when_interpreter_is_missing_or_not_executable(self):
        from runtime.os_pipeline import build_linux_initramfs, OSPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            rootfs = root / "rootfs"
            rootfs.mkdir()
            (rootfs / "init").write_text("#!/bin/sh\ntrue\n", encoding="utf-8")
            with self.assertRaisesRegex(OSPipelineError, "interpreter is missing"):
                build_linux_initramfs(workspace, rootfs, self._authorization())
            (rootfs / "bin").mkdir()
            shell = rootfs / "bin" / "sh"
            shell.write_text("placeholder interpreter", encoding="utf-8")
            shell.chmod(0o644)
            with self.assertRaisesRegex(OSPipelineError, "executable source mode"):
                build_linux_initramfs(workspace, rootfs, self._authorization())

    def test_f01_manifest_records_and_packages_executable_script_interpreter(self):
        import json
        from runtime.os_pipeline import build_linux_initramfs, _parse_newc
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            rootfs = root / "rootfs"
            rootfs.mkdir()
            self._rootfs(rootfs)
            receipt = build_linux_initramfs(workspace, rootfs, self._authorization())
            manifest = json.loads((workspace / "artifacts" / "os" / "initramfs-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["init_entry"]["interpreter"], "/bin/sh")
            entries = {item["path"]: item for item in _parse_newc((workspace / "artifacts" / "os" / "initramfs.cpio").read_bytes())}
            self.assertTrue(entries["bin/sh"]["mode"] & 0o111)
            self.assertEqual(receipt["result"], "PASS")

    def test_f01_newc_parser_rejects_traversal_and_trailing_data(self):
        import stat
        from runtime.os_pipeline import _newc_record, _parse_newc, OSPipelineError
        malicious = _newc_record("../escape", b"payload", stat.S_IFREG | 0o644, 1)
        trailer = _newc_record("TRAILER!!!", b"", 0, 2)
        with self.assertRaises(OSPipelineError):
            _parse_newc(malicious + trailer)
        valid = _newc_record("init", b"#!/bin/sh\n", stat.S_IFREG | 0o755, 1) + _newc_record("TRAILER!!!", b"", 0, 2)
        with self.assertRaises(OSPipelineError):
            _parse_newc(valid + b"unexpected")

    def test_f01_rejects_rootfs_inside_or_ancestor_of_workspace(self):
        from runtime.os_pipeline import build_linux_initramfs, OSPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            nested = workspace / "rootfs"
            nested.mkdir()
            (nested / "init").write_text("#!/bin/sh\ntrue\n", encoding="utf-8")
            with self.assertRaises(OSPipelineError):
                build_linux_initramfs(workspace, nested, self._authorization())
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            rootfs = root / "rootfs"
            rootfs.mkdir()
            (rootfs / "init").write_text("#!/bin/sh\ntrue\n", encoding="utf-8")
            workspace = self._workspace(rootfs / "workspace")
            with self.assertRaises(OSPipelineError):
                build_linux_initramfs(workspace, rootfs, self._authorization())

    def test_run_pipeline_orchestrates_f01_initramfs_and_seals_every_output(self):
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            rootfs = root / "rootfs"
            rootfs.mkdir()
            self._rootfs(rootfs)
            receipt = run_product_pipeline(workspace, "BUILD_INITRAMFS", self._authorization(), rootfs)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["workspace_integrity"]["result"], "PASS")
            self.assertEqual(receipt["independent_validation"]["result"], "PASS")
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertIn("artifacts/os/initramfs.cpio", manifest["artifact_hashes"])
            self.assertIn("artifacts/os/initramfs-manifest.json", manifest["artifact_hashes"])
            self.assertIn("artifacts/os/os-build-package.zip", manifest["artifact_hashes"])
            self.assertFalse(manifest["execution_authorized"])



class DataProfilingTests(unittest.TestCase):
    @staticmethod
    def _workspace(root):
        request = mission(
            mission_id="UF-PROJ-0006", title="Research dataset quality profile",
            objective="Validate records and profile completeness, uniqueness and distributions",
            product_families=["F06"], knowledge_domains=["D01", "D02", "D08"],
        )
        workspace = manufacture_data_knowledge(request, root)
        schema = {
            "type": "object",
            "required": ["id", "value"],
            "additionalProperties": False,
            "properties": {
                "id": {"type": "string", "minLength": 1},
                "value": {"type": "number"},
                "group": {"type": "string"},
            },
        }
        (workspace / "schemas" / "record.schema.json").write_text(json.dumps(schema), encoding="utf-8")
        return workspace

    @staticmethod
    def _authorization():
        return {
            "approved": True, "mission_id": "UF-PROJ-0006",
            "operation": "PROFILE_DATASET", "engine_ids": ["M09", "M16"],
            "authorization_id": "F06-PROFILE-TEST-AUTH",
        }

    @staticmethod
    def _records():
        return [
            {"id": "sample-a", "value": 1.0, "group": "red"},
            {"id": "sample-b", "value": 2.0, "group": "red"},
            {"id": "sample-c", "value": 3.0, "group": "blue"},
        ]

    def test_f06_profiles_schema_validated_dataset_and_packages_outputs(self):
        import zipfile
        from runtime.data_profiling_pipeline import profile_dataset
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            dataset = root / "records.json"
            dataset.write_text(json.dumps(self._records()), encoding="utf-8")
            receipt = profile_dataset(workspace, dataset, self._authorization())
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["record_count"], 3)
            self.assertEqual(receipt["field_count"], 3)
            profile_path = workspace / "artifacts" / "data" / "dataset-profile.json"
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
            self.assertEqual(profile["duplicate_record_count"], 0)
            self.assertIn("id", profile["candidate_key_fields"])
            self.assertEqual(profile["columns"][2]["name"], "value")
            self.assertEqual(profile["columns"][2]["numeric"]["mean"], 2.0)
            self.assertNotIn('"red"', profile_path.read_text(encoding="utf-8"))
            package_path = workspace / receipt["artifact"]["path"]
            with zipfile.ZipFile(package_path) as package:
                self.assertEqual(sorted(package.namelist()), ["dataset-profile.json", "dataset.json"])
                self.assertEqual(package.read("dataset-profile.json"), profile_path.read_bytes())
            self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256(package_path.read_bytes()).hexdigest())
            self.assertTrue((workspace / "evidence" / "dataset-profile-receipt.json").is_file())

    def test_f06_blocks_schema_violations_and_duplicate_json_keys(self):
        from runtime.data_profiling_pipeline import profile_dataset, DataProfilingError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            dataset = root / "records.json"
            dataset.write_text(json.dumps([{"id": "missing-value"}]), encoding="utf-8")
            receipt = profile_dataset(workspace, dataset, self._authorization())
            self.assertEqual(receipt["result"], "FAIL")
            self.assertFalse(receipt["profile_created"])
            self.assertFalse((workspace / "artifacts" / "data" / "dataset-profile-package.zip").exists())
            dataset.write_text('[{"id":"a","id":"b","value":1}]', encoding="utf-8")
            with self.assertRaises(DataProfilingError):
                profile_dataset(workspace, dataset, self._authorization())

    def test_f06_rejects_wrong_engine_scope_and_run_pipeline_seals_all_outputs(self):
        from runtime.data_profiling_pipeline import profile_dataset, DataProfilingError
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            dataset = root / "records.json"
            dataset.write_text(json.dumps(self._records()), encoding="utf-8")
            bad_auth = dict(self._authorization(), engine_ids=["M09"])
            with self.assertRaises(DataProfilingError):
                profile_dataset(workspace, dataset, bad_auth)
            receipt = run_product_pipeline(workspace, "PROFILE_DATASET", self._authorization(), dataset)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["independent_validation"]["result"], "PASS")
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            for name in ("dataset.json", "dataset-profile.json", "dataset-profile-package.zip"):
                self.assertIn("artifacts/data/" + name, manifest["artifact_hashes"])


class VideoPipelineTests(unittest.TestCase):
    @staticmethod
    def _workspace(root):
        request = mission(
            mission_id="UF-PROJ-0014", title="MP4 metadata probe",
            objective="Inspect ISO-BMFF structure and declared media tracks",
            product_families=["F14"], knowledge_domains=["D07"],
        )
        return manufacture_family_template(request, root)

    @staticmethod
    def _authorization():
        return {
            "approved": True, "mission_id": "UF-PROJ-0014",
            "operation": "PROBE_MP4_VIDEO", "engine_ids": ["M27"],
            "authorization_id": "F14-MP4-TEST-AUTH",
        }

    @staticmethod
    def _box(kind, payload):
        return (len(payload) + 8).to_bytes(4, "big") + kind + payload

    @classmethod
    def _mp4(cls):
        ftyp = cls._box(b"ftyp", b"isom" + (0).to_bytes(4, "big") + b"isom")
        mvhd_payload = b"\x00\x00\x00\x00" + (0).to_bytes(4, "big") * 2 + (1000).to_bytes(4, "big") + (2000).to_bytes(4, "big") + b"\x00" * 80
        mvhd = cls._box(b"mvhd", mvhd_payload)
        hdlr_payload = b"\x00" * 4 + b"\x00" * 4 + b"vide" + b"\x00" * 12 + b"Video\x00"
        hdlr = cls._box(b"hdlr", hdlr_payload)
        mdhd_payload = b"\x00" * 4 + (0).to_bytes(4, "big") * 2 + (90000).to_bytes(4, "big") + (180000).to_bytes(4, "big") + b"\x00" * 4
        mdhd = cls._box(b"mdhd", mdhd_payload)
        sample_entry = (8).to_bytes(4, "big") + b"avc1"
        stsd = cls._box(b"stsd", b"\x00" * 4 + (1).to_bytes(4, "big") + sample_entry)
        stsz = cls._box(b"stsz", b"\x00" * 4 + (0).to_bytes(4, "big") + (3).to_bytes(4, "big") + (4).to_bytes(4, "big") * 3)
        stts = cls._box(b"stts", b"\x00" * 4 + (1).to_bytes(4, "big") + (3).to_bytes(4, "big") + (60000).to_bytes(4, "big"))
        stbl = cls._box(b"stbl", stsd + stsz + stts)
        minf = cls._box(b"minf", stbl)
        mdia = cls._box(b"mdia", mdhd + hdlr + minf)
        trak = cls._box(b"trak", mdia)
        moov = cls._box(b"moov", mvhd + trak)
        mdat = cls._box(b"mdat", b"abcdefghijkl")
        return ftyp + moov + mdat

    def test_f14_mp4_parser_extracts_duration_track_codec_and_samples(self):
        from runtime.video_pipeline import inspect_mp4
        result = inspect_mp4(self._mp4())
        self.assertEqual(result["container"], "ISO-BMFF/MP4")
        self.assertEqual(result["major_brand"], "isom")
        self.assertEqual(result["duration_seconds"], 2.0)
        self.assertEqual(result["track_count"], 1)
        track = result["tracks"][0]
        self.assertEqual(track["handler_type"], "vide")
        self.assertEqual(track["sample_entry_codecs"], ["avc1"])
        self.assertEqual(track["sample_count"], 3)
        self.assertFalse(result["media_decoded"])

    def test_f14_mp4_parser_rejects_truncated_and_invalid_box_sizes(self):
        from runtime.video_pipeline import inspect_mp4, VideoPipelineError
        with self.assertRaises(VideoPipelineError):
            inspect_mp4(b"\x00\x00\x00\x20ftyp")
        with self.assertRaises(VideoPipelineError):
            inspect_mp4(self._mp4()[:-2])
        with self.assertRaises(VideoPipelineError):
            inspect_mp4(b"\x00\x00\x00\x04ftyp")

    def test_f14_m27_authorized_probe_writes_hash_bound_report(self):
        from runtime.video_pipeline import probe_mp4_video
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "sample.mp4"
            source.write_bytes(self._mp4())
            receipt = probe_mp4_video(workspace, source, self._authorization())
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["metadata"]["duration_seconds"], 2.0)
            report = workspace / receipt["artifact"]["path"]
            self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256(report.read_bytes()).hexdigest())
            self.assertTrue((workspace / "evidence" / "video-probe-receipt.json").is_file())

    def test_run_pipeline_orchestrates_f14_mp4_probe_and_seals_report(self):
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            source = root / "sample.mp4"
            source.write_bytes(self._mp4())
            receipt = run_product_pipeline(workspace, "PROBE_MP4_VIDEO", self._authorization(), source)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["independent_validation"]["result"], "PASS")
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertIn("artifacts/media/mp4-probe.json", manifest["artifact_hashes"])



class ClassificationPipelineTests(unittest.TestCase):
    @staticmethod
    def _workspace(root):
        request = mission(
            mission_id="UF-PROJ-0030", title="Binary fault classifier",
            objective="Train a bounded binary logistic regression model",
            product_families=["F03"], knowledge_domains=["D01", "D02", "D04"],
        )
        return manufacture_family_template(request, root)

    @staticmethod
    def _authorization():
        return {
            "approved": True, "mission_id": "UF-PROJ-0030",
            "operation": "TRAIN_LOGISTIC_CLASSIFIER",
            "engine_ids": ["M08", "M16"],
            "authorization_id": "F03-LOGISTIC-TEST-AUTH",
        }

    @staticmethod
    def _dataset():
        return {
            "training_features": [[-2, -1], [-1, -2], [-1, -1], [1, 1], [2, 1], [1, 2]],
            "training_targets": [0, 0, 0, 1, 1, 1],
            "validation_features": [[-1.5, -1], [1.5, 1], [-2, -2], [2, 2]],
            "validation_targets": [0, 1, 0, 1],
        }

    def test_f03_trains_logistic_classifier_and_packages_holdout_metrics(self):
        import zipfile
        from runtime.classification_pipeline import train_logistic_classifier
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            dataset = root / "dataset.json"
            dataset.write_text(json.dumps(self._dataset()), encoding="utf-8")
            receipt = train_logistic_classifier(workspace, dataset, self._authorization())
            self.assertEqual(receipt["result"], "TRAINED_EVALUATED")
            self.assertEqual(receipt["model_type"], "binary_logistic_regression")
            self.assertEqual(receipt["validation_metrics"]["accuracy"], 1.0)
            model_path = workspace / "artifacts" / "ai" / "logistic-model.json"
            model = json.loads(model_path.read_text(encoding="utf-8"))
            self.assertEqual(model["feature_count"], 2)
            self.assertEqual(model["validation"]["predictions"], [0, 1, 0, 1])
            package_path = workspace / receipt["artifact"]["path"]
            with zipfile.ZipFile(package_path) as package:
                self.assertEqual(package.namelist(), ["logistic-model.json"])
                self.assertEqual(package.read("logistic-model.json"), model_path.read_bytes())
            self.assertEqual(receipt["artifact"]["sha256"], hashlib.sha256(package_path.read_bytes()).hexdigest())
            self.assertTrue((workspace / "evidence" / "classifier-training-receipt.json").is_file())

    def test_f03_classifier_honors_epoch_bound_and_rejects_huge_numeric_values(self):
        from runtime.classification_pipeline import train_logistic_classifier, ClassificationPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            dataset = root / "dataset.json"
            spec = self._dataset()
            spec["max_epochs"] = 3
            dataset.write_text(json.dumps(spec), encoding="utf-8")
            receipt = train_logistic_classifier(workspace, dataset, self._authorization())
            self.assertLessEqual(receipt["epochs_executed"], 3)
            huge = self._dataset()
            huge["training_features"][0][0] = 10 ** 1000
            dataset.write_text(json.dumps(huge), encoding="utf-8")
            with self.assertRaises(ClassificationPipelineError):
                train_logistic_classifier(workspace, dataset, self._authorization())

    def test_f03_classifier_rejects_non_binary_labels_and_inconsistent_dimensions(self):
        from runtime.classification_pipeline import train_logistic_classifier, ClassificationPipelineError
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            dataset = root / "dataset.json"
            spec = self._dataset()
            spec["training_targets"][0] = 2
            dataset.write_text(json.dumps(spec), encoding="utf-8")
            with self.assertRaises(ClassificationPipelineError):
                train_logistic_classifier(workspace, dataset, self._authorization())
            spec = self._dataset()
            spec["validation_features"][0] = [1]
            dataset.write_text(json.dumps(spec), encoding="utf-8")
            with self.assertRaises(ClassificationPipelineError):
                train_logistic_classifier(workspace, dataset, self._authorization())

    def test_f03_classifier_rejects_wrong_authorization_and_orchestrates_outputs(self):
        from runtime.classification_pipeline import train_logistic_classifier, ClassificationPipelineError
        from runtime.orchestrator import run_product_pipeline
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workspace = self._workspace(root / "workspaces")
            dataset = root / "dataset.json"
            dataset.write_text(json.dumps(self._dataset()), encoding="utf-8")
            bad = dict(self._authorization(), engine_ids=["M08"])
            with self.assertRaises(ClassificationPipelineError):
                train_logistic_classifier(workspace, dataset, bad)
            receipt = run_product_pipeline(workspace, "TRAIN_LOGISTIC_CLASSIFIER", self._authorization(), dataset)
            self.assertEqual(receipt["result"], "PASS")
            self.assertEqual(receipt["functional_result"], "TRAINED_EVALUATED")
            self.assertEqual(receipt["independent_validation"]["result"], "PASS")
            manifest = json.loads((workspace / "project.manifest.json").read_text(encoding="utf-8"))
            self.assertIn("artifacts/ai/logistic-model.json", manifest["artifact_hashes"])
            self.assertIn("artifacts/ai/logistic-model-package.zip", manifest["artifact_hashes"])



class IndependentInitramfsReadbackTests(unittest.TestCase):
    @staticmethod
    def _archive(entries):
        import stat
        from runtime.os_pipeline import _newc_record
        archive = bytearray()
        for inode, (name, payload, executable) in enumerate(entries, start=1):
            mode = stat.S_IFREG | (0o755 if executable else 0o644)
            archive.extend(_newc_record(name, payload, mode, inode))
        archive.extend(_newc_record("TRAILER!!!", b"", 0, len(entries) + 1))
        return bytes(archive)

    def _validate(self, archive):
        from runtime.independent_validation import _validate_newc
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "image.cpio"
            path.write_bytes(archive)
            return _validate_newc(path)

    def test_independent_readback_confirms_present_executable_shebang_interpreter(self):
        archive = self._archive([
            ("init", b"#!/bin/sh\necho ready\n", True),
            ("bin/sh", b"ELF-test-interpreter", True),
        ])
        report = self._validate(archive)
        self.assertEqual(report["interpreter_path"], "/bin/sh")
        self.assertTrue(report["interpreter_verified"])
        self.assertTrue(report["init_executable"])

    def test_independent_readback_rejects_missing_shebang_interpreter(self):
        archive = self._archive([("init", b"#!/bin/sh\necho ready\n", True)])
        from runtime.independent_validation import IndependentValidationError
        with self.assertRaises(IndependentValidationError):
            self._validate(archive)

    def test_independent_readback_rejects_non_executable_shebang_interpreter(self):
        archive = self._archive([
            ("init", b"#!/bin/sh\necho ready\n", True),
            ("bin/sh", b"ELF-test-interpreter", False),
        ])
        from runtime.independent_validation import IndependentValidationError
        with self.assertRaises(IndependentValidationError):
            self._validate(archive)

    def test_independent_readback_rejects_non_executable_init(self):
        archive = self._archive([("init", b"#!/bin/sh\necho ready\n", False)])
        from runtime.independent_validation import IndependentValidationError
        with self.assertRaises(IndependentValidationError):
            self._validate(archive)


if __name__ == "__main__":
    unittest.main()
