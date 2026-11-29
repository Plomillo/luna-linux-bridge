#!/usr/bin/env python3
"""Execute explicit positive/negative/pipeline acceptance cases for all 14 UF products."""
from __future__ import annotations
import argparse, hashlib, importlib, io, json, sys, unittest
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))
sys.path.insert(0, str(UF_ROOT / "tests"))

PRODUCT_CASES = {
    "F01": ["test_f01_builds_reproducible_newc_initramfs_and_package",
            "test_f01_rejects_missing_init_symlink_and_wrong_scope",
            "test_run_pipeline_orchestrates_f01_initramfs_and_seals_every_output"],
    "F02": ["test_authorized_pipeline_compiles_tests_and_emits_zip_receipt",
            "test_f02_refuses_host_fallback_when_isolated_runner_is_unavailable",
            "test_run_pipeline_integrates_f02_test_package_manifest_seal_and_validation"],
    "F03": ["test_f03_pipeline_trains_model_and_evaluates_disjoint_holdout",
            "test_f03_pipeline_rejects_training_holdout_leakage",
            "test_f03_classifier_rejects_wrong_authorization_and_orchestrates_outputs"],
    "F04": ["test_f04_agent_executes_policy_approved_builtin_tools_and_resolves_refs",
            "test_f04_agent_m07_default_deny_blocks_all_steps",
            "test_run_pipeline_orchestrates_f04_agent_and_seals_run_artifact"],
    "F05": ["test_f05_chatbot_matches_intents_collects_slots_and_returns_fallback",
            "test_f05_m07_default_deny_blocks_chat_response_tool",
            "test_run_pipeline_orchestrates_f05_chatbot_and_seals_session_artifact"],
    "F06": ["test_f06_profiles_schema_validated_dataset_and_packages_outputs",
            "test_f06_blocks_schema_violations_and_duplicate_json_keys",
            "test_f06_rejects_wrong_engine_scope_and_run_pipeline_seals_all_outputs"],
    "F07": ["test_f07_toolchain_lexes_compiles_and_evaluates_expressions",
            "test_f07_toolchain_rejects_calls_and_wrong_engine_scope",
            "test_run_pipeline_integrates_f07_toolchain_and_seals_language_artifact"],
    "F08": ["test_f08_builds_digest_pinned_compose_topology_and_package",
            "test_f08_blocks_interface_mismatch_without_publishing_compose",
            "test_f08_rejects_wrong_engine_scope_and_run_pipeline_seals_outputs"],
    "F09": ["test_f09_clean_source_produces_sarif_and_pass_receipt",
            "test_f09_detects_dynamic_execution_shell_and_redacted_secret",
            "test_run_pipeline_preserves_f09_review_required_and_seals_sarif"],
    "F10": ["test_f10_renders_cited_markdown_html_and_reproducible_package",
            "test_f10_rejects_unresolved_citations_before_publication",
            "test_run_pipeline_orchestrates_f10_document_package_and_seals_outputs"],
    "F11": ["test_f11_event_automation_executes_dag_and_records_idempotency",
            "test_f11_rejects_no_rule_match_wrong_engine_scope_and_duplicate_keys",
            "test_run_pipeline_orchestrates_f11_event_automation_and_seals_ledger"],
    "F12": ["test_f12_integrates_dependencies_interfaces_and_deterministic_package",
            "test_f12_blocks_incompatible_interface_versions_without_package",
            "test_run_pipeline_orchestrates_f12_package_manifest_and_integrity_seal"],
    "F13": ["test_f13_calculates_bom_build_order_and_safe_csv_package",
            "test_f13_blocks_interface_mismatch_and_budget_overrun",
            "test_run_pipeline_orchestrates_f13_bom_and_seals_artifacts"],
    "F14": ["test_f14_ppm_transform_changes_pixels_and_emits_receipt",
            "test_f14_pipeline_rejects_unsupported_transform_and_audio_format",
            "test_run_pipeline_orchestrates_f14_image_output_and_integrity_seal"],
}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence-out", type=Path, required=True)
    args = parser.parse_args()
    module = importlib.import_module("test_factory_runtime")
    classes = [value for value in vars(module).values()
               if isinstance(value, type) and issubclass(value, unittest.TestCase)]
    method_owner = {}
    for cls in classes:
        for name in PRODUCT_CASES.values():
            for method in name:
                if hasattr(cls, method):
                    if method in method_owner:
                        raise RuntimeError(f"ambiguous product test method owner: {method}")
                    method_owner[method] = cls
    missing = sorted({method for methods in PRODUCT_CASES.values() for method in methods} - set(method_owner))
    if missing:
        raise RuntimeError("product acceptance test methods are missing: " + ", ".join(missing))

    products = []
    total_tests = 0
    for family, methods in PRODUCT_CASES.items():
        suite = unittest.TestSuite()
        for method in methods:
            suite.addTest(method_owner[method](method))
        stream = io.StringIO()
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
        total_tests += result.testsRun
        failure_ids = {test.id() for test, _ in result.failures + result.errors}
        skipped_ids = {test.id() for test, _ in result.skipped}
        cases = []
        for method in methods:
            test_id = f"{method_owner[method].__module__}.{method_owner[method].__qualname__}.{method}"
            status = "FAIL" if test_id in failure_ids else ("SKIPPED" if test_id in skipped_ids else "PASS")
            cases.append({"test": method, "status": status})
        passed = result.wasSuccessful() and result.testsRun == len(methods) and not result.skipped
        products.append({"family": family, "result": "PASS" if passed else "FAIL",
                         "tests_run": result.testsRun, "required_tests": len(methods), "cases": cases,
                         "test_output_sha256": hashlib.sha256(stream.getvalue().encode("utf-8")).hexdigest()})
    report = {
        "schema_version": "1.0",
        "validator": "UF-F01-F14-PRODUCT-FUNCTIONAL-ACCEPTANCE-V1",
        "result": "PASS" if len(products) == 14 and all(item["result"] == "PASS" for item in products) else "FAIL",
        "product_family_count": len(products),
        "tests_run": total_tests,
        "products": products,
        "coverage_dimensions": ["positive", "negative", "pipeline_integration"],
        "execution_environment": {"python": sys.version.split()[0], "mode": "repository-test-harness"},
        "limitations": [
            "This matrix executes the declared repository product tests; it does not substitute for external deployment acceptance.",
            "F02 has a separate digest-pinned isolated-runner acceptance artifact in the UF workflow.",
            "M14 acceptance receipts are not G23 independent validation or G24 certification.",
        ],
        "certification_status": "NOT_CERTIFIED",
        "independent_validation": "NOT_PERFORMED",
    }
    canonical = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    report["evidence_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
    args.evidence_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"result": report["result"], "product_family_count": len(products),
                      "tests_run": total_tests, "evidence_sha256": report["evidence_sha256"]}, sort_keys=True))
    return 0 if report["result"] == "PASS" else 1

if __name__ == "__main__":
    raise SystemExit(main())
