import sys
import unittest
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))

from runtime.engine_processors import process_engine
from UNIVERSAL_TECHNOLOGY_FACTORY.runtime.engine_processors import process_engine as package_process_engine
from runtime.engine_runtime import ENGINE_SPECS, EngineDispatchError


class EngineProcessorTests(unittest.TestCase):
    def test_processor_imports_through_repository_package_path(self):
        result = package_process_engine("M01", {"request": "Package import works"})
        self.assertEqual(result["normalized_request"], "Package import works")

    def test_all_27_processors_return_their_declared_output_contracts(self):
        payloads = {
            "M01": {"request": "Normalize this request"},
            "M02": {"objective": "Design. Verify.", "constraints": ["No execution"]},
            "M03": {"components": [{"id": "core"}]},
            "M04": {"software_requirements": {"language": "Python"}},
            "M05": {"platform_targets": ["x86_64-linux"]},
            "M06": {"model_requirements": {"family": "transformer"}},
            "M07": {"agent_requirements": {"purpose": "triage"}},
            "M08": {"training_objective": "Classify documents", "evaluation_criteria": ["F1 >= 0.9"]},
            "M09": {"data_requirements": {"format": "JSONL"}},
            "M10": {"language_or_target": "python3.12", "build_inputs": {"entry": "main.py"}},
            "M11": {"components": [{"id": "api"}], "integration_constraints": {"network": "disabled"}},
            "M12": {"observed_failure": "ImportError", "reproduction_context": {"step": "import"}},
            "M13": {"baseline_metrics": {"latency_ms": 100}, "optimization_target": {"latency_ms": 80}},
            "M14": {"acceptance_criteria": ["returns 200"], "test_subject": {"service": "api"}},
            "M15": {"assets": ["binary"], "trust_boundaries": ["host/container"]},
            "M16": {"release_artifacts": ["app.tar"], "target_platforms": ["linux-x86_64"]},
            "M17": {"claims": ["reproducible build"], "evidence_scope": {"release": "1.0"}},
            "M18": {"service_objectives": {"availability": "99.9%"}, "operational_context": {"tier": "production"}},
            "M19": {"model_or_tensor_spec": {"dtype": "fp16"}, "quality_thresholds": {"accuracy_drop": 0.01}},
            "M20": {"artifact_spec": {"format": "tar"}, "compression_constraints": {"lossless": True}},
            "M21": {"component_inventory": ["unused-module"], "retention_constraints": {"public_api": True}},
            "M22": {"language_requirements": {"typing": "static"}},
            "M23": {"language_spec": {"name": "L"}, "target_architecture": {"isa": "x86_64"}},
            "M24": {"source_ecosystems": ["Python"], "target_ecosystems": ["WASM"]},
            "M25": {"image_brief": "Icon", "image_constraints": {"format": "PNG"}},
            "M26": {"audio_brief": "Narration", "audio_constraints": {"sample_rate": 48000}},
            "M27": {"video_brief": "Demo", "video_constraints": {"fps": 30}},
        }
        self.assertEqual(set(payloads), set(ENGINE_SPECS))
        for engine_id, payload in payloads.items():
            with self.subTest(engine_id=engine_id):
                result = process_engine(engine_id, payload)
                self.assertEqual(set(result), set(ENGINE_SPECS[engine_id]["outputs"]))
                if engine_id not in {"M01", "M02", "M03"}:
                    order = result["work_order"]
                    self.assertEqual(order["engine_id"], engine_id)
                    self.assertEqual(order["status"], "SPECIFICATION_ONLY")
                    self.assertFalse(order["execution_authorized"])
                    self.assertEqual(order["acceptance_status"], "NOT_VERIFIED")
                    self.assertEqual(len(order["input_sha256"]), 64)

    def test_m01_normalizes_text_and_flags_underspecified_qualifiers(self):
        result = process_engine("M01", {"request": "  Build   it soon.\nUse Python. "})
        self.assertEqual(result["normalized_request"], "Build it soon. Use Python.")
        self.assertEqual(len(result["ambiguities"]), 1)
        self.assertIn("soon", result["ambiguities"][0]["markers"])
        self.assertEqual(result["classification_status"], "AMBIGUOUS")
        self.assertEqual(result["classification_method"], "MULTILINGUAL_E5_CORPUS_PROTOTYPE_COSINE")

    def test_m01_uses_semantic_embeddings_for_intent_and_family(self):
        result = process_engine("M01", {"request": "Build a Linux initramfs"})
        self.assertEqual(result["intent_candidates"][0]["category"], "CREATE", msg=str(result))
        self.assertEqual(result["family_candidates"][0]["category"], "F01", msg=str(result))
        self.assertGreaterEqual(result["intent_candidates"][0]["confidence"], 0.10)
        self.assertGreaterEqual(result["family_candidates"][0]["confidence"], 0.10)
        self.assertEqual(result["semantic_model"]["embedding_dimension"], 384)
        self.assertEqual(len(result["semantic_model"]["model_sha256"]), 64)
        self.assertEqual(len(result["semantic_model"]["corpus_sha256"]), 64)
        self.assertGreaterEqual(result["semantic_model"]["validation_metrics"]["joint_accuracy"], 0.70)
        self.assertEqual(result["semantic_model"]["training_sample_count"], 57)
        self.assertEqual(result["semantic_model"]["validation_sample_count"], 57)
        self.assertEqual(len(result["clause_evidence"]), 1)

    def test_m01_distinguishes_creation_from_integration_semantically(self):
        result = process_engine("M01", {
            "request": "Connect existing API services and software modules into one working system",
        })
        self.assertEqual(result["intent_candidates"][0]["category"], "INTEGRATE", msg=str(result))
        self.assertEqual(result["family_candidates"][0]["category"], "F12", msg=str(result))

    def test_m01_classifies_spanish_paraphrase_semantically(self):
        result = process_engine("M01", {
            "request": "Necesito fabricar un entorno Linux que pueda iniciar desde cero",
        })
        self.assertEqual(result["intent_candidates"][0]["category"], "CREATE")
        self.assertEqual(result["family_candidates"][0]["category"], "F01")

    def test_m01_marks_underspecified_qualifier_as_ambiguous(self):
        result = process_engine("M01", {"request": "Build a Linux initramfs soon"})
        self.assertEqual(result["classification_status"], "AMBIGUOUS")
        self.assertIn("soon", result["ambiguities"][0]["markers"])

    def test_m01_handles_spanish_negated_action(self):
        result = process_engine("M01", {"request": "No quiero construir un kernel"})
        self.assertEqual(result["intent_candidates"], [])
        self.assertEqual(result["family_candidates"][0]["category"], "F01")
        self.assertEqual(result["classification_status"], "NEGATED")

    def test_m01_preserves_ambiguity_when_intents_or_families_conflict(self):
        result = process_engine("M01", {
            "request": "Build a Linux kernel and train a neural network",
        })
        self.assertEqual(result["classification_status"], "AMBIGUOUS")
        self.assertIn("CREATE", {item["category"] for item in result["intent_candidates"]}, msg=str(result))
        self.assertIn("TRAIN", {item["category"] for item in result["intent_candidates"]})
        self.assertIn("F01", {item["category"] for item in result["family_candidates"]}, msg=str(result))
        self.assertIn("F03", {item["category"] for item in result["family_candidates"]}, msg=str(result))
        self.assertEqual(len(result["clause_evidence"]), 2)

    def test_m01_does_not_promote_negated_action_to_intent(self):
        result = process_engine("M01", {"request": "Do not build a Linux initramfs"})
        self.assertEqual(result["intent_candidates"], [])
        self.assertEqual(result["classification_status"], "NEGATED")

    def test_m01_rejects_blank_request(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M01", {"request": "  "})

    def test_m02_decomposes_objective_and_turns_constraints_into_gates(self):
        result = process_engine("M02", {
            "objective": "Design API. Add tests.",
            "constraints": ["No network access", "Must be reproducible"],
        })
        self.assertEqual(len(result["work_breakdown"]["steps"]), 2)
        self.assertEqual(len(result["work_breakdown"]["acceptance_gates"]), 2)
        self.assertFalse(result["work_breakdown"]["execution_authorized"])
        self.assertTrue(all(g["status"] == "NOT_VERIFIED" for g in result["work_breakdown"]["acceptance_gates"]))

    def test_m02_accepts_multiline_constraint_text(self):
        result = process_engine("M02", {"objective": "Deliver safely", "constraints": "No execution\nNo secrets"})
        self.assertEqual(len(result["work_breakdown"]["acceptance_gates"]), 2)

    def test_m02_builds_explicit_delivery_plan_and_completeness_gates(self):
        result = process_engine("M02", {
            "objective": "Design API. Add tests.",
            "constraints": ["No network access"],
            "deliverables": ["API specification", "Test report"],
            "acceptance_criteria": ["API contract passes", "All tests pass"],
            "verification_methods": ["Independent contract tests", "CI run"],
            "dependencies": ["Approved schema"],
            "risks": ["Schema drift"],
            "milestones": ["Design review", "Acceptance"],
        })
        plan = result["delivery_plan"]
        self.assertEqual(plan["plan_status"], "COMPLETE_DRAFT")
        self.assertEqual(plan["missing_plan_elements"], [])
        self.assertEqual(len(plan["deliverables"]), 2)
        self.assertEqual(plan["acceptance_criteria"][1]["verification_method"], "CI run")
        self.assertTrue(all(item["status"] == "NOT_VERIFIED" for item in plan["acceptance_criteria"]))
        self.assertFalse(plan["execution_authorized"])

    def test_m02_marks_underspecified_plan_without_inventing_elements(self):
        result = process_engine("M02", {
            "objective": "Build a service",
            "constraints": ["No external network"],
        })
        plan = result["delivery_plan"]
        self.assertEqual(plan["plan_status"], "INCOMPLETE_DRAFT")
        self.assertIn("deliverables_defined", plan["missing_plan_elements"])
        self.assertIn("acceptance_criteria_defined", plan["missing_plan_elements"])
        self.assertEqual(plan["deliverables"], [])
        self.assertEqual(plan["acceptance_criteria"], [])

    def test_m02_rejects_verification_method_count_mismatch(self):
        with self.assertRaisesRegex(EngineDispatchError, "one shared method or one method per"):
            process_engine("M02", {
                "objective": "Build service", "constraints": ["No network"],
                "acceptance_criteria": ["A", "B"], "verification_methods": ["Test A", "Test B", "Test C"],
            })

    def test_m02_rejects_duplicate_normalized_deliverables(self):
        with self.assertRaisesRegex(EngineDispatchError, "duplicate items"):
            process_engine("M02", {
                "objective": "Build service", "constraints": ["No network"],
                "deliverables": ["API report", " API   report "],
            })

    def test_m02_rejects_invalid_constraints(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M02", {"objective": "Deliver", "constraints": [""]})

    def test_m03_builds_deterministic_topological_order(self):
        result = process_engine("M03", {"components": [
            {"id": "app", "depends_on": ["lib"]},
            {"id": "cli"},
            {"id": "lib"},
        ]})
        self.assertEqual(result["dependency_inventory"]["topological_order"], ["cli", "lib", "app"])

    def test_m02_rejects_empty_constraints(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M02", {"objective": "Deliver", "constraints": []})

    def test_m03_rejects_duplicate_dependencies_after_normalization(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M03", {"components": [
                {"id": "lib"},
                {"id": "app", "depends_on": ["lib", " lib "]},
            ]})

    def test_m03_detects_unknown_dependency(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M03", {"components": [{"id": "app", "depends_on": ["missing"]}]})

    def test_m03_detects_dependency_cycle(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M03", {"components": [
                {"id": "a", "depends_on": ["b"]},
                {"id": "b", "depends_on": ["a"]},
            ]})

    def test_m03_detects_duplicate_ids(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M03", {"components": [{"id": "x"}, {"id": "x"}]})

    def test_m03_checks_declared_capability_compatibility(self):
        result = process_engine("M03", {"components": [
            {"id": "provider", "provides": {"python": "3.12"}},
            {"id": "consumer", "depends_on": ["provider"], "requires": {"python": "3.12"}},
        ]})
        self.assertEqual(result["compatibility_checks"][0]["status"], "SATISFIED")

    def test_m03_does_not_accept_unrelated_capability_provider(self):
        result = process_engine("M03", {"components": [
            {"id": "provider", "provides": {"python": "3.12"}},
            {"id": "consumer", "requires": {"python": "3.12"}},
        ]})
        check = result["compatibility_checks"][0]
        self.assertEqual(check["status"], "UNSATISFIED")
        self.assertEqual(check["compatible_providers"], [])
        self.assertEqual(check["unrelated_provider_candidates"], ["provider"])

    def test_m03_accepts_transitive_dependency_provider(self):
        result = process_engine("M03", {"components": [
            {"id": "provider", "provides": {"python": "3.12"}},
            {"id": "adapter", "depends_on": ["provider"]},
            {"id": "consumer", "depends_on": ["adapter"], "requires": {"python": "3.12"}},
        ]})
        self.assertEqual(result["compatibility_checks"][0]["status"], "SATISFIED")
        self.assertEqual(result["compatibility_checks"][0]["compatible_providers"], ["provider"])

    def test_m03_marks_multiple_compatible_ancestor_providers_ambiguous(self):
        result = process_engine("M03", {"components": [
            {"id": "provider-a", "provides": {"python": "3.12"}},
            {"id": "provider-b", "provides": {"python": "3.12"}},
            {"id": "consumer", "depends_on": ["provider-a", "provider-b"], "requires": {"python": "3.12"}},
        ]})
        self.assertEqual(result["compatibility_checks"][0]["status"], "AMBIGUOUS")
        self.assertEqual(result["compatibility_checks"][0]["compatible_providers"], ["provider-a", "provider-b"])

    def test_m03_reports_unsatisfied_capability(self):
        result = process_engine("M03", {"components": [
            {"id": "consumer", "requires": {"python": "3.12"}},
        ]})
        self.assertEqual(result["compatibility_checks"][0]["status"], "UNSATISFIED")

    def test_m04_maps_each_requirement_to_a_verification_record(self):
        result = process_engine("M04", {"software_requirements": {
            "language": "Python", "runtime": "3.12", "network": "disabled",
        }})
        trace = result["test_spec"]["requirements_traceability"]
        self.assertEqual([item["requirement_id"] for item in trace], ["SWR-001", "SWR-002", "SWR-003"])
        self.assertEqual([item["source_key"] for item in trace], ["language", "network", "runtime"])
        self.assertTrue(all(item["status"] == "NOT_VERIFIED" for item in trace))
        self.assertFalse(result["software_build_spec"]["build_authorized"])

    def test_m04_requirement_traceability_is_stable_for_mapping_key_order(self):
        left = process_engine("M04", {"software_requirements": {"language": "Python", "runtime": "3.12"}})
        right = process_engine("M04", {"software_requirements": {"runtime": "3.12", "language": "Python"}})
        self.assertEqual(left["test_spec"]["requirements_traceability"], right["test_spec"]["requirements_traceability"])

    def test_m04_rejects_oversized_requirement_collections(self):
        with self.assertRaisesRegex(EngineDispatchError, "4096 entries"):
            process_engine("M04", {"software_requirements": [f"R{i}" for i in range(4097)]})

    def test_specialized_work_orders_are_deterministic_and_non_authorizing(self):
        payload = {"software_requirements": {"language": "Python"}}
        first = process_engine("M04", payload)["work_order"]
        second = process_engine("M04", payload)["work_order"]
        changed = process_engine("M04", {"software_requirements": {"language": "Rust"}})["work_order"]
        self.assertEqual(first, second)
        self.assertNotEqual(first["input_sha256"], changed["input_sha256"])
        self.assertNotEqual(first["work_order_id"], changed["work_order_id"])
        self.assertFalse(first["execution_authorized"])
        self.assertEqual(first["acceptance_status"], "NOT_VERIFIED")

    def test_m11_builds_declared_integration_edges(self):
        result = process_engine("M11", {"components": [
            {"id": "core"},
            {"id": "api", "depends_on": ["core"]},
        ], "integration_constraints": {"network": "disabled"}})
        self.assertEqual(result["integration_graph"]["edges"], [
            {"from": "core", "to": "api", "status": "DECLARED_NOT_VERIFIED"},
        ])
        self.assertEqual(result["integration_graph"]["graph_status"], "DECLARED_NOT_VERIFIED")

    def test_m11_rejects_unknown_component_dependency(self):
        with self.assertRaisesRegex(EngineDispatchError, "unknown dependency"):
            process_engine("M11", {"components": [
                {"id": "api", "depends_on": ["missing"]},
            ], "integration_constraints": {"network": "disabled"}})

    def test_m11_rejects_dependency_cycle(self):
        with self.assertRaisesRegex(EngineDispatchError, "dependency cycle"):
            process_engine("M11", {"components": [
                {"id": "a", "depends_on": ["b"]},
                {"id": "b", "depends_on": ["a"]},
            ], "integration_constraints": {"network": "disabled"}})

    def test_m14_assigns_stable_ids_and_keeps_criteria_unverified(self):
        result = process_engine("M14", {
            "acceptance_criteria": ["API responds 200", "No data loss"],
            "test_subject": {"service": "api"},
        })
        matrix = result["verification_matrix"]
        self.assertEqual([item["criterion_id"] for item in matrix], ["AC-001", "AC-002"])
        self.assertTrue(all(item["status"] == "NOT_VERIFIED" for item in matrix))
        self.assertTrue(all(item["evidence_refs"] == [] for item in matrix))

    def test_m17_assigns_claim_ids_without_inventing_evidence(self):
        result = process_engine("M17", {
            "claims": ["Reproducible build", "No network access"],
            "evidence_scope": {"release": "1.0"},
        })
        matrix = result["evidence_matrix"]
        self.assertEqual([item["claim_id"] for item in matrix], ["CLM-001", "CLM-002"])
        self.assertTrue(all(item["evidence"] == [] for item in matrix))
        self.assertTrue(all(item["status"] == "EVIDENCE_REQUIRED" for item in matrix))

    def test_m05_assigns_platform_target_ids_without_claiming_validation(self):
        result = process_engine("M05", {"platform_targets": ["x86_64-linux", "aarch64-linux"]})
        records = result["os_build_spec"]["platform_target_records"]
        self.assertEqual([item["target_id"] for item in records], ["PLAT-001", "PLAT-002"])
        self.assertTrue(all(item["status"] == "NOT_VALIDATED" for item in records))

    def test_m08_assigns_evaluation_criterion_ids(self):
        result = process_engine("M08", {
            "training_objective": "Classify documents",
            "evaluation_criteria": ["F1 >= 0.9", "Recall >= 0.95"],
        })
        records = result["evaluation_plan"]["criterion_records"]
        self.assertEqual([item["criterion_id"] for item in records], ["EVAL-001", "EVAL-002"])
        self.assertTrue(all(item["status"] == "NOT_EVALUATED" for item in records))

    def test_m15_assigns_threat_ids_without_claiming_assessment(self):
        result = process_engine("M15", {
            "assets": ["release binary", "signing key"],
            "trust_boundaries": ["CI runner", "release storage"],
        })
        records = result["threat_register"]
        self.assertEqual([item["threat_id"] for item in records], ["THR-001", "THR-002"])
        self.assertTrue(all(item["analysis_status"] == "NOT_ASSESSED" for item in records))

    def test_specialized_work_orders_materialize_all_stages_as_unexecuted_records(self):
        result = process_engine("M05", {"platform_targets": ["x86_64-linux"]})
        stages = result["work_order"]["stage_records"]
        self.assertGreaterEqual(len(stages), 5)
        self.assertEqual([item["stage_id"] for item in stages], [f"STG-{i:03d}" for i in range(1, len(stages) + 1)])
        self.assertTrue(all(item["status"] == "NOT_STARTED" for item in stages))
        self.assertTrue(all(item["execution_authorized"] is False for item in stages))

    def test_processor_rejects_non_json_values(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M01", {"request": object()})

    def test_m11_rejects_duplicate_component_ids(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M11", {
                "components": [{"id": "api"}, {"id": "api"}],
                "integration_constraints": {"network": "off"},
            })

    def test_m24_bounds_interoperability_matrix_size(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M24", {
                "source_ecosystems": [f"S{i}" for i in range(65)],
                "target_ecosystems": [f"T{i}" for i in range(65)],
            })

    def test_unimplemented_engine_is_rejected(self):
        with self.assertRaises(EngineDispatchError):
            process_engine("M99", {"software_requirements": "build"})


if __name__ == "__main__":
    unittest.main()
