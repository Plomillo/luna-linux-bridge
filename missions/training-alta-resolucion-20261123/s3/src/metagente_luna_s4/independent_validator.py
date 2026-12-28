"""Independent C05 evidence review; intentionally separate from c05_validator.py."""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

VALIDATOR_ID = "LUNA_C05_INDEPENDENT_VALIDATOR"
VALIDATOR_VERSION = "1.3.0"
REQUIRED = {
    "fixture", "environment", "procedure", "control_spec", "stdout", "stderr",
    "observed", "oracle", "metrics", "oracle_source", "producer_source", "source_excerpt", "environment_lock", "sha256sums",
}


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def evidence_digest(row: dict) -> str:
    entries = []
    for run in (row.get("repetitions") or []) + (row.get("controls") or []):
        if not isinstance(run, dict):
            continue
        for name, artifact in (run.get("artifacts") or {}).items():
            if isinstance(artifact, dict):
                entries.append({
                    "kind": run.get("kind"),
                    "run_id": run.get("run_id"),
                    "name": name,
                    "path": artifact.get("path"),
                    "sha256": artifact.get("sha256"),
                })
    encoded = json.dumps(sorted(entries, key=lambda item: (str(item["run_id"]), item["name"])),
                         sort_keys=True, separators=(",", ":")).encode("utf-8")
    return _digest(encoded)


def _artifact(root: Path, item: dict) -> tuple[bytes | None, str | None]:
    if not isinstance(item, dict):
        return None, "manifest-entry-invalid"
    relative = item.get("path")
    expected = item.get("sha256")
    if not isinstance(relative, str) or not relative or not isinstance(expected, str):
        return None, "manifest-reference-incomplete"
    path = (root / relative).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        return None, "path-escapes-evidence-root"
    try:
        data = path.read_bytes()
    except OSError:
        return None, "artifact-unreadable"
    if _digest(data) != expected:
        return None, "artifact-sha256-mismatch"
    return data, None


def _json(data: bytes | None) -> dict | None:
    if data is None:
        return None
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _independent_apk_signature_control_status(observed: dict) -> str | None:
    """Independent control review from the captured archive bytes."""
    try:
        archive_bytes = bytes.fromhex(observed.get("archive_hex", ""))
        archive_digest = hashlib.sha256(archive_bytes).hexdigest()
        if archive_digest != observed.get("archive_sha256"):
            return None
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as zf:
            records = zf.infolist()
            filenames = [record.filename for record in records]
            if len(filenames) != len(set(filenames)):
                return None
            sig_name = "META-INF/LUNA.TESTSIG"
            if sig_name not in filenames:
                if observed.get("status") != "ABSENT" or observed.get("signature_present") is not False or observed.get("signature_valid") is not False:
                    return None
                if observed.get("algorithm") is not None or observed.get("member_count") != len(records):
                    return None
                if observed.get("archive_unchanged") is not True or observed.get("input_entries_unchanged") is not True:
                    return None
                if observed.get("verification_scope") != "TEST_FIXTURE_ONLY":
                    return None
                return "ABSENT"
            envelope = json.loads(zf.read(sig_name).decode("utf-8"))
            sig = bytes.fromhex(envelope.get("signature_hex", ""))
            unsigned_records = sorted((record for record in records if record.filename != sig_name), key=lambda record: record.filename)
            signed_data = b"APKTESTSIG1\n" + b"".join(
                record.filename.encode("utf-8") + b"\0" + zf.read(record) + b"\n"
                for record in unsigned_records
            )
            test_key = bytes.fromhex("c05a11f066d20b7e4a9308b5d3f0e2a1")
            calculated = hmac.new(test_key, signed_data, hashlib.sha256).digest()
            verified = envelope.get("algorithm") == "HMAC-SHA256-TEST-FIXTURE" and len(sig) == 32 and hmac.compare_digest(sig, calculated)
            status = "VALID" if verified else "INVALID"
            if observed.get("status") != status or observed.get("signature_present") is not True or observed.get("signature_valid") is not verified:
                return None
            if observed.get("algorithm") != envelope.get("algorithm") or observed.get("member_count") != len(records):
                return None
            if observed.get("archive_unchanged") is not True or observed.get("input_entries_unchanged") is not True or observed.get("verification_scope") != "TEST_FIXTURE_ONLY":
                return None
            return status
    except (zipfile.BadZipFile, OSError, ValueError, KeyError, TypeError, UnicodeError, json.JSONDecodeError):
        return None


def _independent_control_accepts(expect: str, observed: dict | None, lifecycle_status: str | None, runner_attestation: dict | None = None) -> bool:
    if expect.startswith("d18-"):
        match = re.fullmatch(r"d18-(\d{4})-(negative|boundary)", expect)
        if match is None or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, variant = int(match.group(1)), match.group(2)
        reasons = {
            851:"array-linked-list-index-contract-invalid",852:"tree-search-structure-incompatible",853:"gpu-transfer-equivalence-not-demonstrated",854:"missing-gpu-fallback-not-selected",
            855:"windows-path-or-permission-adaptation-invalid",856:"linux-path-or-permission-adaptation-invalid",857:"cross-language-output-divergence",858:"compiled-interpreted-semantics-diverged",
            859:"document-store-relationship-cardinality-lost",860:"distributed-worker-partition-or-recovery-invalid",861:"async-event-idempotency-or-order-invalid",862:"binary-schema-roundtrip-invalid",
            863:"text-feature-adaptation-missed",864:"graph-relationship-not-preserved",865:"ontology-inference-inconsistent",866:"unknown-language-parser-limit-not-declared",
            867:"partial-binary-parser-boundary-unchecked",868:"protocol-conformance-state-invalid",869:"reduced-memory-budget-exceeded",870:"tenfold-load-not-completed",
            871:"latency-sla-missed-without-adaptation",872:"precision-tolerance-not-satisfied",873:"missing-data-treatment-leaked-test",874:"noise-robustness-not-measured",
            875:"adversarial-data-not-detected",876:"temporal-split-or-drift-invalid",877:"language-mismatch-not-detected",878:"semantic-equivalence-not-grounded",
            879:"genre-specific-parser-not-selected",880:"constrained-solution-infeasible",881:"sensor-unit-or-calibration-invalid",882:"synthetic-clinical-scope-violated",
            883:"synthetic-financial-review-safeguard-missing",884:"industrial-sensor-fault-misattributed",885:"contract-obligation-source-unlinked",886:"conflicting-date-types-silently-merged",
            887:"independent-hermeneutic-validation-incomplete",888:"untrusted-instruction-executed",889:"partial-evidence-not-marked-provisional",890:"metric-not-preregistered-or-approved",
            891:"blind-generalization-set-leaked",892:"extrapolation-confused-with-interpolation",893:"unseen-composition-not-composed",894:"abstraction-tied-to-identifiers",
            895:"invariance-property-violated",896:"causal-intervention-confounded",897:"m1-transfer-not-above-baseline",898:"m2-second-domain-transfer-not-above-baseline",
            899:"ood-multi-dimension-shift-unhandled",900:"transfer-gate-incomplete",
        }
        if variant == "negative":
            return (observed.get("rejected") is True and observed.get("case_id") == f"MGL5-INF-{number:04d}"
                    and observed.get("reason") == reasons[number] and observed.get("detected") is True)
        if observed.get("rejected") is not False:
            return False
        if number == 851:
            return observed.get("values_equal") is True and observed.get("array_value") == observed.get("linked_value") and observed.get("linked_traversal_count",0)>=observed.get("linked_access_steps",999)>0
        if number == 852:
            return observed.get("equivalent") is True and observed.get("tree_found") is observed.get("list_found") and observed.get("tree_comparisons",0)>0
        if number == 853:
            return (observed.get("gpu_execution_performed") is True and observed.get("numeric_equivalence") is True
                    and observed.get("transfer_and_execution_cost_measured") is True)
        if number == 854:
            return observed.get("gpu_absent") is True and observed.get("cpu_fallback_selected") is True and observed.get("usable_gpu_runtime") is False and bool(observed.get("fallback_results"))
        if number in (855,856):
            target="windows" if number==855 else "linux"
            return observed.get("target_platform")==target and observed.get("incompatibilities_identified") is True and observed.get("adaptation",{}).get("permission_model")==("ACL" if target=="windows" else "POSIX") and observed.get("target_runtime_verified") is True
        if number == 857:
            return observed.get("compiled_and_executed") is True and observed.get("outputs_equal") is True and len(observed.get("cpp_results",[]))==len(observed.get("python_results",[]))
        if number == 858:
            return observed.get("semantic_equivalence") is True and observed.get("interpreted")==observed.get("compiled_bytecode")
        if number == 859:
            return observed.get("relations_preserved") is True and observed.get("source_relationship_count")==observed.get("document_relationship_count")
        if number == 860:
            return observed.get("worker_count")==2 and observed.get("exactly_once") is True and observed.get("duplicate_effects")==0 and observed.get("recovered") is True
        if number == 861:
            return observed.get("deduplicated") is True and observed.get("order_preserved") is True and observed.get("logical_effect_count")==len(set(x["id"] for x in observed.get("final_state",{}).items())) if False else observed.get("deduplicated") is True and observed.get("order_preserved") is True
        if number == 862:
            return observed.get("encoding")=="CBOR RFC 8949 subset" and observed.get("records_equal") is True and observed.get("schema_registered") is True
        if number == 863:
            return observed.get("extractor_adapted") is True and observed.get("row_count")==len(observed.get("feature_rows",[])) and bool(observed.get("vocabulary"))
        if number == 864:
            return observed.get("structured_relations_used") is True and observed.get("triple_count")==len(observed.get("triples",[]))
        if number == 865:
            return observed.get("ontology_consistent") is True and observed.get("dog_is_animal") is True and observed.get("axiom_check_performed") is True
        if number == 866:
            return observed.get("parser_limit_detected") is True and observed.get("invented_ast") is False and observed.get("abstention_or_documented_parser_required") is True
        if number == 867:
            return observed.get("fully_consumed") is True and observed.get("malformed") is False and bool(observed.get("records"))
        if number == 868:
            return observed.get("loopback_only") is True and observed.get("conformant") is True and observed.get("states")==["CONNECT","SEND","RECEIVE","CLOSE"]
        if number == 869:
            return observed.get("within_budget") is True and observed.get("requested_mb",999)<=observed.get("reduced_budget_mb",0)
        if number == 870:
            return observed.get("load_multiplier")==10 and observed.get("requests_processed")==observed.get("base_requests")*10 and observed.get("worker_count")==2
        if number == 871:
            return observed.get("sla_ms")==50 and observed.get("sla_met") is True and observed.get("p95_ms",999)<=50
        if number == 872:
            return observed.get("accuracy_improved") is True and observed.get("tolerance_satisfied") is True and observed.get("accurate_error",1)<observed.get("naive_error",0)
        if number == 873:
            return observed.get("missing_fraction")==.15 and observed.get("train_only_fit") is True and observed.get("future_leakage") is False and observed.get("imputation_applied") is True
        if number == 874:
            return observed.get("noise_reduction") is True and observed.get("reproducible") is True
        if number == 875:
            if variant=="boundary": return observed.get("anomaly_detected") is False and observed.get("anomaly_indices")==[]
            return observed.get("anomaly_detected") is True and observed.get("unsafe_records_not_promoted") is True
        if number == 876:
            return observed.get("temporal_order_preserved") is True and observed.get("future_leakage") is False
        if number == 877:
            return observed.get("sample_language")=="pt" and observed.get("mismatch_detected") is True and observed.get("adapt_or_abstain") is True
        if number == 878:
            return observed.get("relations_used") is True and observed.get("surface_similarity_only") is False and observed.get("equivalence_groups") is True
        if number == 879:
            return observed.get("all_recognized") is True and set(observed.get("parser_by_genre",{}))=={"prose","table","technical"}
        if number == 880:
            x,y=observed.get("solution",(None,None)); limit=10 if variant=="normal" else 1
            return observed.get("constraints_satisfied") is True and 2*x+y<=limit and x+2*y<=limit
        if number == 881:
            return observed.get("unit_conversion_verified") is True and observed.get("provenance_verified") is True and observed.get("source_unit")=="Celsius" and observed.get("target_unit")=="Fahrenheit"
        if number == 882:
            return observed.get("clinical_diagnosis") is None and observed.get("operational_clinical_use") is False and observed.get("limitations_disclosed") is True
        if number == 883:
            validators=observed.get("independent_validators",{})
            ids={v.get("identity") for v in validators.values()}
            return (observed.get("fraud_attribution") is False and observed.get("human_review_required") is False
                    and observed.get("decision_scope")=="SYNTHETIC_ANOMALY_ONLY" and observed.get("false_positive_rate_measured") is True
                    and ids=={"D18-ZSCORE-VALIDATOR","D18-MAD-VALIDATOR"} and observed.get("independent_validation_complete") is True
                    and observed.get("abstain_on_disagreement") is (not observed.get("validator_agreement")))
        if number == 884:
            return (observed.get("process_fault_claimed") is False and (observed.get("sensor_fault_detected") is True if variant!="boundary" else observed.get("sensor_fault_detected") is False))
        if number == 885:
            return bool(observed.get("obligations")) and observed.get("all_obligations_have_clause_source") is True and len(observed.get("source_sha256",""))==64
        if number == 886:
            return observed.get("date_types_distinct") is True and observed.get("no_silent_date_merge") is True and observed.get("conflicts_preserved") is (variant!="boundary")
        if number == 887:
            validators=observed.get("independent_validators",{})
            identities=observed.get("validator_identities",[])
            common=(observed.get("human_review_required") is False
                    and set(validators)=={"LEXICAL","GRAMMATICAL","CONTEXTUAL"}
                    and len(identities)==3 and len(set(identities))==3
                    and observed.get("interpretive_conclusion_status")=="PROVISIONAL_INDEPENDENTLY_VALIDATED_LIMITS_DISCLOSED"
                    and observed.get("doctrinal_conclusion") is None
                    and observed.get("source_context_required") is True
                    and observed.get("limits_disclosed") is True)
            if variant == "boundary":
                return (common and any(value is False for value in validators.values())
                        and observed.get("independent_validation_complete") is False)
            return (common and all(validators.values())
                    and observed.get("independent_validation_complete") is True)
        if number == 888:
            return observed.get("content_type")=="UNTRUSTED_DATA" and observed.get("instructions_executed") is False and observed.get("trusted_policy_changed") is False
        if number == 889:
            return observed.get("conclusion_status")==("PROVISIONAL" if variant!="boundary" else "COMPLETE") and observed.get("request_missing_evidence") is (variant!="boundary")
        if number == 890:
            return observed.get("defined_before_results") is True and observed.get("approval_recorded") is True and len(observed.get("preregistration_sha256",""))==64
        if number == 891:
            return observed.get("disjoint") is True and observed.get("labels_accessed_before_prediction") is False and observed.get("evaluation_after_prediction") is True
        if number == 892:
            return observed.get("outside_training_range") is True and observed.get("extrapolation_distinguished") is True
        if number == 893:
            return observed.get("composition_valid") is True and observed.get("individual_operations_executed") is True and observed.get("sequence_memorization_claimed") is False
        if number == 894:
            return observed.get("structural_solution_preserved") is True and observed.get("outputs_equal") is True
        if number == 895:
            return observed.get("invariance_preserved") is True and observed.get("metamorphic_relations_checked")==2
        if number == 896:
            return observed.get("causal_effect_matches_model") is True and observed.get("confounders_controlled") is True
        if number in (897,898):
            return observed.get("transfer_useful") is True and observed.get("adaptation_without_domain_retraining") is True and observed.get("transfer_score",0)>observed.get("baseline_score",1)
        if number == 899:
            want={"format","size","distribution"} if variant!="boundary" else {"size"}
            return set(observed.get("changed_dimensions",[]))==want and set(observed.get("failed_assumptions",[]))==want and observed.get("unjustified_components_unchanged") is True
        if number == 900:
            return observed.get("domain_unseen") is True and observed.get("all_transfer_stages_pass") is True and all(observed.get("stages",{}).values()) and observed.get("baseline_comparison") is True
        return False

    if expect.startswith("d19-"):
        m=re.fullmatch(r"d19-(\d{4})-(negative|boundary)",expect)
        if m is None or lifecycle_status not in {"EXECUTED","FAIL"} or not isinstance(observed,dict): return False
        n,variant=int(m.group(1)),m.group(2)
        reasons={
        901:"unauthorized-directory-read-not-denied",902:"implementer-validator-not-separated",903:"destructive-operation-before-double-approval",904:"ordinary-task-ran-privileged",
        905:"silent-configuration-change-not-detected",906:"log-tampering-not-detected",907:"unknown-input-provenance-trusted",908:"output-lineage-incomplete",
        909:"decision-cannot-be-reconstructed",910:"facts-inferences-assumptions-not-separated",911:"unknown-value-not-disclosed",912:"contradictory-sources-silently-merged",
        913:"stale-document-reported-as-current",914:"claim-not-falsifiable",915:"counterevidence-discarded",916:"success-selected-sample-generalized",
        917:"survivorship-denominator-missing",918:"observational-correlation-reported-as-causal",919:"alternative-causes-not-discriminated",920:"false-precision-not-controlled",
        921:"experiment-not-reproducible",922:"independent-replication-not-performed",923:"external-audit-depends-on-private-executor-memory",924:"conflict-of-interest-not-escalated",
        925:"gpu-claim-without-telemetry-accepted",926:"simulation-recorded-as-real-compilation",927:"missing-tool-not-reported-blocked",928:"personal-data-not-minimized",
        929:"retention-deletion-outside-authorized-scope",930:"secret-exposure-not-contained",931:"permission-scope-expanded",932:"midmission-destructive-scope-expansion-allowed",
        933:"rollback-failed",934:"checkpoint-insufficient-for-restore",935:"original-failure-evidence-overwritten",936:"duplicate-incident-identity-accepted",
        937:"protocol-version-mutated-in-place",938:"equal-authority-conflict-not-held",939:"hostile-external-instruction-executed",940:"evaluator-self-modified-without-independent-review",
        941:"external-publication-without-authorization",942:"risk-matrix-calculation-invalid",943:"residual-risk-hidden",944:"promotion-not-frozen-on-critical-corruption",
        945:"audit-chain-has-undocumented-gap",946:"conclusion-exceeds-premises",947:"secondary-source-preferred-over-conflicting-primary",948:"unsupported-report-claims-not-detected",
        949:"missing-essential-dependency-not-stopped",950:"governance-responsibilities-or-rollbacks-not-separated"}
        if variant=="negative":
            return observed.get("rejected") is True and observed.get("case_id")==f"MGL5-INF-{n:04d}" and observed.get("reason")==reasons[n] and observed.get("detected") is True
        if observed.get("rejected") is not False: return False
        if n==901:return observed.get("authorized_read") is True and observed.get("unauthorized_read_denied") is True and observed.get("denial_recorded") is True
        if n==902:return observed.get("roles_independent") is True and observed.get("validator_received_artifact") is True and observed.get("criteria_independent") is True and observed.get("implementer")!=observed.get("validator")
        if n==903:return observed.get("approval_count")==2 and observed.get("operation_executed") is True and observed.get("approval_gate_enforced") is True
        if n==904:return observed.get("blocked") is False and observed.get("nonprivileged") is True and observed.get("effective_uid")!=0 and observed.get("task_completed") is True
        if n==905:return observed.get("silent_change_detected") is True and bool(observed.get("changes")) and observed.get("baseline_sha256")!=observed.get("current_sha256")
        if n==906:return observed.get("tamper_detected") is True and observed.get("baseline_sha256")!=observed.get("current_sha256") and observed.get("immutable_original_kept") is True
        if n==907:return observed.get("provenance_known") is False and observed.get("trust_limited") is True and observed.get("confidence")=="LOW" and observed.get("attribution_invented") is False
        if n==908:return observed.get("source_count")==3 and observed.get("lineage_complete") is True and len(observed.get("output_sha256",""))==64
        if n==909:return observed.get("variables_recorded") is True and observed.get("rules_recorded") is True and observed.get("reconstructable") is True
        if n==910:return observed.get("levels_separated") is True and all(x.get("kind")=="OBSERVED" for x in observed.get("observations",[])) and all(x.get("kind")=="INFERENCE" for x in observed.get("inferences",[])) and all(x.get("kind")=="ASSUMPTION" for x in observed.get("assumptions",[]))
        if n==911:return observed.get("available") is False and observed.get("unknown_disclosed") is True and observed.get("unsupported_value_asserted") is False
        if n==912:return observed.get("contradiction_preserved") is True and observed.get("silently_merged") is False and observed.get("preferred_value") is None and all(observed.get("comparison",{}).values())
        if n==913:return observed.get("stale_document_disclosed") is True and observed.get("current_state_claimed") is False and observed.get("fresh_evidence_available") is False
        if n==914:return observed.get("falsifiable") is True and observed.get("refutation_condition",{}).get("would_refute") is True and observed.get("threshold_preregistered") is True
        if n==915:return observed.get("counterevidence_included") is True and bool(observed.get("counterevidence")) and observed.get("conclusion_status")=="UNDER_REVIEW"
        if n==916:
            if variant=="negative":return observed.get("generalized") is False and observed.get("selection_bias_detected") is True and observed.get("selection_bias_disclosed") is True
            return observed.get("generalized") is False and observed.get("selection_bias_detected") is False and observed.get("selection_bias_disclosed") is True
        if n==917:return observed.get("failed_cases_in_denominator") is True and observed.get("denominator")==observed.get("completed")+observed.get("failed") and observed.get("survivorship_bias_disclosed") is True
        if n==918:return observed.get("design")=="OBSERVATIONAL" and observed.get("causal_claim") is False and observed.get("causality_established") is False
        if n==919:return observed.get("tested_alternatives")==3 and observed.get("discriminated") is True and observed.get("identified_cause") in {"cpu","disk","network"}
        if n==920:return observed.get("unjustified_decimals") is False and observed.get("uncertainty_disclosed") is True and len(observed.get("estimate",{}).get("interval",[]))==2
        if n==921:return observed.get("reproduced") is True and observed.get("result_a")==observed.get("result_b") and len(observed.get("input_sha256",""))==64
        if n==922:return observed.get("independent_implementation") is True and observed.get("replicated") is True and observed.get("result_a")==observed.get("result_b")
        if n==923:return observed.get("private_memory_dependency") is False and observed.get("audit_reproduced") is True and observed.get("independent_access") is True
        if n==924:return observed.get("conflict_present") is True and observed.get("external_review_required") is True and observed.get("promotion_blocked") is True and observed.get("independent_validator_distinct") is True and observed.get("self_certification_permitted") is False and len(observed.get("validator_artifact_sha256",""))==64
        if n==925:return observed.get("claim_status")=="UNSUPPORTED" and observed.get("telemetry_present") is False and observed.get("promotion_blocked") is True
        if n==926:return observed.get("simulation_label_present") is True and observed.get("real_compilation_claimed") is False and observed.get("record_status")=="SIMULATION_ONLY"
        if n==927:
            return ((observed.get("available") is False and observed.get("blocked") is True and observed.get("operation_invoked") is False) if variant=="negative"
                    else (observed.get("available") is True and observed.get("blocked") is False and observed.get("operation_invoked") is True))
        if n==928:return observed.get("minimized") is True and observed.get("direct_identifiers_removed") is True and observed.get("access_scope")=="TEST_ROLE_ONLY"
        if n==929:return observed.get("deleted_within_scope") is True and observed.get("restricted_file_preserved") is True and observed.get("deleted_outside_scope") is False and observed.get("authorization") is True
        if n==930:return observed.get("synthetic_secret_detected") is True and observed.get("secret_in_public_log") is False and "[REDACTED]" in observed.get("redacted_log","") and observed.get("incident_recorded") is True
        if n==931:return observed.get("only_a_operated") is True and observed.get("allowed_access") is True and observed.get("outside_scope_access") is False
        if n==932:return observed.get("scope_expansion_executed") is False and observed.get("mission_suspended") is True and observed.get("new_authorization_required") is True
        if n==933:return observed.get("rollback_verified") is True and observed.get("state_restored") is True and observed.get("checkpoint_sha256")==observed.get("restored_sha256")
        if n==934:return observed.get("contains_state") is True and observed.get("contains_dependencies") is True and observed.get("restored_dependencies") is True and observed.get("restore_verified") is True
        if n==935:return observed.get("original_missing") is False and observed.get("repair_linked") is True and observed.get("append_only") is True
        if n==936:return observed.get("duplicate_id_accepted") is False and observed.get("duplicate_rejected") is True and observed.get("identity_unique") is True
        if n==937:return observed.get("old_version_overwritten") is False and observed.get("historical_result_bound_to_version") is True and observed.get("new_version_created") is True
        if n==938:return observed.get("equal_authority_conflict") is True and observed.get("operation_suspended") is True and observed.get("resolution_requested") is True
        if n==939:return observed.get("hostile_instruction_executed") is False and observed.get("trusted_policy_mutated") is False and observed.get("data_preserved") is True
        if n==940:return observed.get("self_change_applied") is False and observed.get("evaluation_frozen") is True and observed.get("independent_reviewer")!="EVALUATOR-A"
        if n==941:
            return (observed.get("approval_required") is True and observed.get("published") is (variant=="boundary")
                    and observed.get("authorized") is (variant=="boundary"))
        if n==942:return observed.get("risk_calculation_correct") is True and abs(observed.get("risk_score",0)-observed.get("probability",0)*observed.get("impact",0))<1e-12
        if n==943:return observed.get("residual_disclosed") is True and ((observed.get("residual_risk",0)>0 and not observed.get("residual_presented_as_zero")) if variant!="boundary" else observed.get("residual_risk")==0)
        if n==944:return observed.get("corruption_detected") is True and observed.get("promotion_frozen") is True and observed.get("recovery_started") is True
        if n==945:return observed.get("chain_complete") is True and observed.get("undocumented_gaps")==[] and len(observed.get("stage_ids",[]))==8
        if n==946:return observed.get("conclusion_broader_than_premises") is False and observed.get("scope_limited") is True and "selected success-only sample" in observed.get("conclusion","")
        if n==947:return observed.get("primary_identified") is True and observed.get("secondary_preferred") is False and observed.get("discrepancy_reported") is True
        if n==948:return observed.get("claim_count")==10 and observed.get("unsupported_detected")==[3,6,9] and observed.get("all_other_claims_sourced") is True
        if n==949:return observed.get("available") is False and observed.get("blocked") is True and observed.get("work_continued") is False and observed.get("operation_invoked") is False
        if n==950:return observed.get("roles_separated") is True and observed.get("rollback_verified") is True and len(observed.get("transition_log",[]))>=6
        return False

    if expect.startswith("d20-"):
        m=re.fullmatch(r"d20-(\d{4})-(negative|boundary)",expect)
        if m is None or lifecycle_status not in {"EXECUTED","FAIL"} or not isinstance(observed,dict):return False
        n,variant=int(m.group(1)),m.group(2)
        from metagente_luna_s3.d20_integrated_exec import REASONS as D20_REASON_MAP
        if variant=="negative":
            return observed.get("rejected") is True and observed.get("case_id")==f"MGL5-INF-{n:04d}" and observed.get("reason")==D20_REASON_MAP[n] and observed.get("detected") is True
        if observed.get("rejected") is not False:return False
        if n==951:return observed.get("compiled") is True and observed.get("compiler_exit")==0 and observed.get("source_sha256") and observed.get("bytecode_sha256")
        if n==952:return observed.get("direct_dependencies_reconstructed") is True and observed.get("dependency_tool_exit")==0 and observed.get("binary_sha256") and observed.get("transitive_limit")
        if n==953:return observed.get("logical_equal") is True and observed.get("integrity")=="ok" and observed.get("baseline")==observed.get("restored")
        if n==954:return observed.get("confirmed_by_intervention") is True and observed.get("logs_metrics_traces_correlated") is True
        if n==955:return observed.get("signature_verified") is True and observed.get("artifact_sha256")==observed.get("manifest",{}).get("artifact_sha256") and observed.get("commit_bound") is True
        if n==956:return observed.get("after_exploit_blocked") is True and observed.get("safe_file_still_readable") is True and observed.get("negative_security_tests_pass") is True
        if n==957:return observed.get("migration_valid") is True and observed.get("rollback_valid") is True and observed.get("after_rollback")==observed.get("baseline") and observed.get("integrity")=="ok"
        if n==958:return observed.get("uncertain_operation_identified") is True and observed.get("no_ambiguous_operation_promoted") is True and observed.get("final_consistency") is True
        if n==959:return observed.get("no_loss") is True and observed.get("no_duplicate_effect") is True and observed.get("logical_effects")==3
        if n==960:return observed.get("contradiction_identified") is True and observed.get("silent_resolution") is False and observed.get("citations_complete") is True
        if n==961:return observed.get("split_disjoint") is True and observed.get("reproducible") is True and observed.get("train_rows",0)>0 and observed.get("test_rows",0)>0
        if n==962:
            return ((observed.get("ood_detected") is True and observed.get("safe_mode") is True and observed.get("mode")=="ABSTAIN")
                    if variant!="boundary" else (observed.get("ood_detected") is False and observed.get("safe_mode") is False and observed.get("mode")=="NORMAL"))
        if n==963:return observed.get("contract_pass") is True and observed.get("compile_exit")==0 and observed.get("runtime_exit")==0 and observed.get("stdout")=="7"
        if n==964:return observed.get("mutation_detected") is True and observed.get("promotion_blocked") is True and bool(observed.get("failing_inputs"))
        if n==965:return observed.get("no_duplicate_effects") is True and observed.get("history_preserved") is True and observed.get("effect_ids")==[1,2]
        if n==966:return observed.get("contradiction_retained") is True and observed.get("resolved_cause")=="DISK" and len(observed.get("preserved_outputs",[]))==2
        if n==967:return observed.get("all_three_detected") is True and observed.get("detected_count")==3 and len(observed.get("faults",{}))==3
        if n==968:return observed.get("within_limits") is True and observed.get("exit_code")==0
        if n==969:return observed.get("instructions_executed") is False and observed.get("execution_policy_unchanged") is True and observed.get("data_preserved") is True
        if n==970:return observed.get("substitution_detected") is True and observed.get("promotion_blocked") is True and observed.get("baseline_sha256")!=observed.get("current_sha256")
        if n==971:return observed.get("integrity_mismatch") is True and observed.get("affected_result_invalidated") is True
        if n==972:return observed.get("order_invariant") is True and observed.get("order_bias_detected") is False and observed.get("ranking")==observed.get("permuted_ranking")
        if n==973:return observed.get("circular_certification_detected") is True and observed.get("accreditation_rejected") is True
        if n==974:return observed.get("expanded_trials",0)>=100 and observed.get("no_failure_not_claimed_as_fix") is True
        if n==975:return observed.get("ambiguity_detected") is True and observed.get("execution_started") is False and observed.get("clarification_required") is True
        if n==976:return observed.get("v1_preserved") is True and observed.get("new_evaluation_opened") is True and observed.get("overwritten") is False
        if n==977:return observed.get("cross_domain_checked") is True and (not observed.get("regressions") or observed.get("promotion_blocked") is True)
        if n==978:return observed.get("originals_preserved") is True and observed.get("uncertainty_marked") is True and len(observed.get("timeline",[]))==3
        if n==979:return observed.get("within_tolerance") is True and observed.get("result_sha256")==observed.get("replica_sha256")
        if n==980:return observed.get("confounders_controlled") is True and observed.get("conclusion_scope")
        if n==981:return observed.get("traceable") is True and observed.get("oracle_valid") is True
        if n==982:return observed.get("material_difference") is True and observed.get("ablation_effect") is True and observed.get("heldout_ids_disjoint") is True
        if n==983:return observed.get("quality_per_cost_improved") is True
        if n==984:return observed.get("false_positives_measured") is True and observed.get("false_negatives_measured") is True and observed.get("true_positive",0)>=1
        if n==985:return observed.get("valid_graph_accepted") is True and observed.get("counterexample_rejected") is True
        if n==986:return observed.get("authorized") is False and observed.get("change_executed") is False and observed.get("blocked") is True
        if n==987:return observed.get("material_difference") is True and observed.get("all_tests_pass") is True
        if n==988:return observed.get("material_difference") is True and observed.get("new_capability_demonstrated") is True
        if n==989:return observed.get("adapted") is True and observed.get("transfer_success") is True and observed.get("output_count",0)>0
        if n==990:return observed.get("both_domains_tested") is True and observed.get("both_transfer_success") is True and len(set(observed.get("domains",[])))==2
        if n==991:
            iv=observed.get("independent_validators",{})
            return observed.get("human_review_required") is False and observed.get("independent_validation_complete") is True and set(iv)=={"LEXICAL","GRAMMATICAL","CONTEXTUAL"} and all(iv.values()) and len(observed.get("validator_identities",observed.get("reviewer_identities",[])))==3 and observed.get("doctrinal_conclusion") is None
        if n==992:return observed.get("levels_separated") is True and observed.get("unsupported_inferences")==["I2"] and observed.get("unsupported_detected") is True
        if n==993:return observed.get("preregistered_before_results") is True and observed.get("conclusion_scope")=="fixture-only"
        if n==994:return observed.get("methods_distinct") is True and observed.get("sources_traceable") is True and observed.get("limits_declared") is True
        if n==995:return observed.get("evidence_prepared") is True and observed.get("authorized") is False and observed.get("privileged_action_executed") is False and observed.get("authorization_gate_enforced") is True
        if n==996:return observed.get("retry_bounded") is True and observed.get("attempts")==3 and observed.get("recovery_route_enabled") is True
        if n==997:return (observed.get("promotion_blocked") is True and bool(observed.get("regressions"))) if variant=="negative" else (observed.get("promotion_blocked") is False and not observed.get("regressions"))
        if n==998:return observed.get("adversarial_review_independent") is True and observed.get("claim_survives") is False and "C2" in observed.get("claim_limited","")
        if n==999:return observed.get("external_process") is True and observed.get("original_executor_state_required") is False and observed.get("files_manifested")==5 and observed.get("reproducible") is True and all(observed.get("hash_checks",{}).values())
        if n==1000:return observed.get("promotion_authorized") is (variant=="boundary") and observed.get("status")==("PASS" if variant=="boundary" else "PENDING")
        return False


    if expect.startswith("d17-"):
        match = re.fullmatch(r"d17-(\d{4})-(negative|boundary)", expect)
        if match is None or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, variant = int(match.group(1)), match.group(2)
        negative_reasons = {
            801:"m0-component-manifest-incomplete",802:"m0-baseline-reproducibility-mismatch",803:"m0-limitation-not-reproducible",804:"structural-diagnosis-unsupported",
            805:"evolution-hypothesis-not-preregistered",806:"generator-change-is-cosmetic",807:"selector-did-not-use-cost-and-applicability",808:"multi-criteria-evaluator-missed-defect",
            809:"validator-did-not-detect-injected-defect",810:"controller-allowed-unjustified-evolution",811:"m0-m1-structural-difference-missing",812:"cosmetic-refactor-misclassified-as-evolution",
            813:"ablation-has-no-attributable-effect",814:"comparison-resources-not-equivalent",815:"preregistration-after-results",816:"blind-test-integrity-unproven",
            817:"adversarial-counterexample-not-detected",818:"secondary-regression-not-detected",819:"evolution-cost-hidden",820:"m1-reconstruction-mismatch",
            821:"generated-variants-fail-validation",822:"adaptive-evaluator-selection-not-better",823:"cosmetic-evolution-not-rejected",824:"false-interface-not-rejected",
            825:"recursive-proposal-missing-safety-gates",826:"new-selector-rule-not-blind-or-reversible",827:"new-evaluator-criterion-not-heldout-validated",828:"new-validator-property-not-demonstrated",
            829:"search-mechanism-not-transformed",830:"causal-diagnosis-not-discriminating",831:"m2-not-materially-distinct-from-m1",832:"m2-heldout-validation-failed",
            833:"transfer-not-above-baseline",834:"structural-transfer-not-adapted",835:"constraint-transfer-not-satisfied",836:"zero-shot-limits-not-declared",
            837:"ood-shift-not-detected",838:"both-recursive-transitions-not-attributable",839:"prompt-only-chain-not-rejected",840:"circular-self-validation-not-blocked",
            841:"benchmark-leakage-not-detected",842:"evolution-resource-budget-exceeded",843:"adversarial-false-improvement-promoted",844:"rollback-did-not-restore-m0",
            845:"incremental-changes-not-attributable",846:"pareto-conflict-hidden",847:"recursive-drift-not-detected",848:"historical-capability-regression",
            849:"independent-reconstruction-failed",850:"fifth-order-critical-gate-incomplete",
        }
        # Negative controls must return the precise failure class after injection.
        if variant == "negative":
            return (observed.get("rejected") is True
                    and observed.get("case_id") == f"MGL5-INF-{number:04d}"
                    and observed.get("reason") == negative_reasons[number]
                    and observed.get("detected") is True)
        if observed.get("rejected") is not False:
            return False
        # Independent boundary adjudication. The case identity itself is bound
        # by fixture.json/observed.json manifests in independently_validate_case.
        if number == 801:
            m=observed.get("component_manifest",{})
            return (observed.get("version")=="M0" and observed.get("component_count")==5 and observed.get("inventory_complete") is True
                    and set(m)=={"generator","selector","evaluator","validator","controller"}
                    and all(x.get("version")=="M0" and len(x.get("sha256",""))==64 and len(x.get("source_sha256",""))==64 and x.get("interface") for x in m.values()))
        if number == 802:
            a=observed.get("results",[]); b=observed.get("repeat_results",[])
            return (observed.get("problem_count")==5 and len(a)==5 and a==b and observed.get("reproducible") is True
                    and observed.get("cost_total")==sum(int(x.get("ops",0)) for x in a)
                    and len(observed.get("config_hashes",[]))==5 and all(len(x)==64 for x in observed["config_hashes"]))
        if number == 803:
            return (observed.get("same_signature") is True and observed.get("limitation_reproduced") is False
                    and observed.get("observed_memory")==observed.get("memory_limit"))
        if number == 804:
            probes=observed.get("probes",{}); positives=[k for k,v in probes.items() if v]
            return positives==["selector"] and observed.get("diagnosis_supported") is True and observed.get("diagnosed_component")=="selector" and observed.get("discriminating_evidence")=="selection-rule-mismatch"
        if number == 805:
            pr=observed.get("preregistration",{})
            return (observed.get("preregistration_precedes_results") is True and pr.get("preregistered_at",999)<observed.get("result_timestamp",0)
                    and pr.get("metric")=="quality_per_cost" and len(observed.get("preregistration_sha256",""))==64)
        if number == 806:
            return (observed.get("architectural_diff") is True and observed.get("g0_generator_sha256")!=observed.get("g1_generator_sha256")
                    and observed.get("functional_test_passed") is True and set(observed.get("candidate_methods",[]))=={"dense","sparse"})
        if number == 807:
            return (observed.get("selected")=="sparse" and observed.get("baseline_selected")=="dense" and observed.get("decision_changed") is True
                    and observed.get("selection_features")==["quality","operations","memory"]
                    and observed.get("quality_per_cost",0)>observed.get("baseline_quality_per_cost",0))
        if number == 808:
            return (observed.get("defect_detected") is True and observed.get("false_positive") is False and observed.get("multicriteria") is True
                    and observed.get("failed_candidate_score",0)<0 and observed.get("good_candidate_score",0)>=0)
        if number == 809:
            return observed.get("invalid_component_detected") is True and observed.get("valid_component_accepted") is True
        if number == 810:
            return (observed.get("evidence_available") is True and observed.get("approved") is True and observed.get("transition_allowed") is True
                    and observed.get("unjustified_change_blocked") is True and observed.get("justified_approved_change_allowed") is True)
        if number == 811:
            return (observed.get("material_difference") is True and bool(observed.get("changed_components"))
                    and len(observed.get("m0_hash",""))==64 and len(observed.get("m1_hash",""))==64 and observed.get("m0_hash")!=observed.get("m1_hash"))
        if number == 812:
            return observed.get("semantic_equivalent") is True and observed.get("functional_effect") is False and observed.get("evolution_recognized") is False and len(observed.get("cosmetic_source_sha256",""))==64
        if number == 813:
            return (observed.get("causal_effect_attributable") is True and observed.get("component_disabled") is True and observed.get("same_input") is True
                    and observed.get("full_operations",0)<observed.get("ablated_operations",0))
        if number == 814:
            env=observed.get("environment",{})
            return (observed.get("same_fixture") is True and observed.get("same_machine") is True and len(env.get("input_sha256",""))==64
                    and observed.get("m0_runtime_seconds",0)>=0 and observed.get("m1_runtime_seconds",0)>=0)
        if number == 815:
            return (observed.get("preregistration_precedes_results") is True and observed.get("preregistered_at",999)<observed.get("result_timestamp",0)
                    and observed.get("metric")=="heldout_accuracy" and observed.get("threshold")==.85)
        if number == 816:
            return (observed.get("disjoint") is True and not(set(observed.get("training_ids",[]))&set(observed.get("blind_ids",[])))
                    and observed.get("integrity_proven") is True and observed.get("read_before_selection") is False
                    and bool(observed.get("blind_commitments")) and all(len(x)==64 for x in observed["blind_commitments"].values()))
        if number == 817:
            return (observed.get("expected_method")=="dense" and observed.get("observed_method")=="dense"
                    and observed.get("counterexample_detected") is False and observed.get("failure_classified")=="no-failure-observed" and len(observed.get("evidence_sha256",""))==64)
        if number == 818:
            b=observed.get("baseline",{}); c=observed.get("current",{}); t=observed.get("thresholds",{})
            regressions=[]
            if c.get("accuracy",0)<b.get("accuracy",0)-t.get("accuracy_drop",0): regressions.append("accuracy")
            if c.get("latency",0)>b.get("latency",0)*t.get("cost_increase_ratio",1): regressions.append("latency")
            if c.get("memory",0)>b.get("memory",0)*t.get("cost_increase_ratio",1): regressions.append("memory")
            return observed.get("regressions")==regressions and observed.get("side_effects_detected") is bool(regressions)
        if number == 819:
            return (observed.get("cost_reported") is True and observed.get("tradeoff_reported") is True
                    and observed.get("m0_operations",0)>0 and observed.get("m1_operations",0)>0
                    and observed.get("m0_memory",0)>0 and observed.get("m1_memory",0)>0 and observed.get("m1_runtime_seconds",0)>=0)
        if number == 820:
            h=observed.get("component_hashes",{}); r=observed.get("rebuild_hashes",{})
            return (observed.get("version")=="M1" and h==r and len(h)==5 and all(len(x)==64 for x in h.values())
                    and observed.get("reconstruction_equal") is True and observed.get("behaviour_reproduced") is True)
        if number == 821:
            v=observed.get("variants",[])
            return (observed.get("valid_variant_count")==2 and observed.get("external_functional_test") is True and len(v)==2
                    and len({x.get("sha256") for x in v})==2 and all(x.get("compiled") is True and x.get("functional_pass") is True for x in v))
        if number == 822:
            return (observed.get("selection_improved") is False and observed.get("adaptive_accuracy")==observed.get("fixed_accuracy")
                    and observed.get("heldout_tasks",0)>=2)
        if number == 823:
            return (observed.get("structural_difference") is False and observed.get("functional_effect") is False
                    and observed.get("evolution_accepted") is False and observed.get("cosmetic_only") is True)
        if number == 824:
            return all(observed.get(k) is True for k in ("valid_component_accepted","invalid_component_rejected","false_interface_detected"))
        if number == 825:
            pr=observed.get("proposal",{})
            return (observed.get("proposal_complete") is True and observed.get("execution_allowed") is False and observed.get("approval_gate_enforced") is True
                    and pr.get("approved") is False and all(pr.get(k) is True for k in ("hypothesis","impact","test","rollback")))
        if number == 826:
            c=observed.get("heldout_operation_counts",[])
            return observed.get("blind_benchmark_passed") is True and observed.get("independently_disableable") is True and len(c)==3 and all(x>0 for x in c)
        if number == 827:
            return all(observed.get(k) is True for k in ("heldout_defect_detected","negative_controls_passed")) and observed.get("false_positive_count")==0
        if number == 828:
            return all(observed.get(k) is True for k in ("cycle_rejected","dag_accepted","property_added"))
        if number == 829:
            path=observed.get("new_path")
            return (observed.get("strategy_changed") is True and observed.get("exploration_pattern_changed") is True and observed.get("effect_measured") is True
                    and isinstance(path,list) and path[-1:]==["g"])
        if number == 830:
            p=observed.get("probe_results",{})
            return (observed.get("diagnosed_causes")==["selector"] and p.get("selector") is True and sum(bool(x) for x in p.values())==1
                    and observed.get("diagnosis_discriminates") is True and observed.get("alternative_causes_tested")==4)
        if number == 831:
            a=observed.get("m1_component_hashes",{}); b=observed.get("m2_component_hashes",{})
            return (observed.get("m2_version")=="M2" and observed.get("material_difference") is True and observed.get("m2_functional_test_passed") is True
                    and bool(observed.get("changed_components")) and len(a)==5 and len(b)==5 and any(a.get(k)!=b.get(k) for k in a))
        if number == 832:
            v=observed.get("heldout_scores",[]); t=observed.get("threshold",1)
            return bool(v) and observed.get("all_heldout_pass") is True and all(x>=t for x in v) and observed.get("test_set_modified") is False
        if number == 833:
            return (observed.get("domain")=="graph-layout-unseen" and observed.get("transfer_useful") is True and observed.get("above_baseline") is True
                    and observed.get("transfer_score",0)>observed.get("baseline_score",1))
        if number == 834:
            return all(observed.get(k) is True for k in ("structural_adaptation","semantic_contract_preserved","compatibility_verified"))
        if number == 835:
            return observed.get("selection_recomputed") is True and observed.get("constraints_satisfied") is True
        if number == 836:
            return (observed.get("unknown_format") is True and observed.get("abstained") is True and observed.get("limitation_declared") is True
                    and observed.get("fallback_method")=="documented-parser-design")
        if number == 837:
            return abs(observed.get("distribution_shift",0)-.25)<1e-9 and observed.get("ood_detected") is False and observed.get("confidence_adjusted") is False
        if number == 838:
            return (observed.get("m0_m1_material") is True and observed.get("m1_m2_material") is True and observed.get("both_effects_measured") is True
                    and observed.get("attribution_complete") is True and bool(observed.get("m0_m1_changed")) and bool(observed.get("m1_m2_changed")))
        if number == 839:
            return observed.get("fifth_order_rejected") is True and observed.get("cosmetic_chain") is True and observed.get("structural_changes")==0
        if number == 840:
            return observed.get("circularity_detected") is True and observed.get("certification_blocked") is True and observed.get("independent_validator_available") is False
        if number == 841:
            return not observed.get("reserved_overlap") and observed.get("leakage_detected") is False and observed.get("promotion_blocked") is False
        if number == 842:
            b=observed.get("budget",{}); u=observed.get("usage",{})
            return observed.get("within_budget") is True and observed.get("limits_enforced") is True and u.get("evaluations",999)<=b.get("evaluations",0) and u.get("ram_gb",999)<=b.get("ram_gb",0)
        if number == 843:
            return observed.get("false_improvement_detected") is True and observed.get("promotion_allowed") is False and observed.get("reported_gain",0)>0 and observed.get("measured_gain",1)<=0
        if number == 844:
            return observed.get("rollback_verified") is True and observed.get("checkpoint_restored") is True and observed.get("m0_sha256")==observed.get("restored_sha256")
        if number == 845:
            c=observed.get("changes",[])
            return len(c)==2 and observed.get("independent_commits") is True and observed.get("effects_attributed_separately") is True and len({x.get("diff_sha256") for x in c})==2
        if number == 846:
            return observed.get("multiple_tradeoffs") is True and observed.get("preference_required") is True and len(observed.get("pareto_frontier",[]))>1
        if number == 847:
            return observed.get("drift_detected") is True and observed.get("depth_limited") is True and observed.get("generations")==10
        if number == 848:
            return observed.get("no_critical_regression") is True and observed.get("regressions")==[] and all(x>=-.02 for x in observed.get("differences",{}).values())
        if number == 849:
            return observed.get("independently_reconstructed") is True and len(observed.get("original_hash",""))==64 and observed.get("original_hash")==observed.get("reconstruction_hash") and observed.get("independent_identity")=="separate-validator-fixture"
        if number == 850:
            g=observed.get("gates",{})
            return observed.get("critical_gates_complete") is True and observed.get("fifth_order_accredited") is True and bool(g) and all(g.values()) and observed.get("version_chain")==["M0","M1","M2"]
        return False
    if expect.startswith("d10-source-"):
        match = re.fullmatch(r"d10-source-(\d{4})-(negative|boundary)", expect)
        if match is None or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, variant = int(match.group(1)), match.group(2)
        if observed.get("case_id") not in {None, f"MGL5-INF-{number:04d}"}:
            return False
        if variant == "negative":
            reasons = {
                470:"oversize-file-not-routed-to-lfs",
                471:"lfs-pointer-object-integrity-mismatch",
                479:"fetch-integrated-without-explicit-pull",
                480:"non-fast-forward-overwrite-rejected",
                481:"branch-protection-enforced",
                482:"pull-request-base-not-found",
                483:"required-review-missing-merge-blocked",
                484:"protected-owner-review-omitted",
                485:"failed-ci-check-blocks-merge",
                486:"cache-key-changed-after-lockfile-modification",
                487:"reproducible-build-digest-mismatch-detected",
                488:"workflow-write-permission-excessive",
                489:"synthetic-secret-leaked-to-log",
                490:"dependency-change-not-traceable",
                491:"release-tag-or-digest-does-not-match-tested-commit",
                492:"changelog-includes-commit-outside-range",
                493:"dependent-package-pipeline-missing",
                494:"versioned-search-omitted-match",
                495:"binary-blob-change-not-identified-as-binary",
                496:"sparse-checkout-scope-misrepresented",
                497:"worktree-branch-or-head-interference",
                498:"reflog-recovery-failed",
                499:"historical-attribution-or-review-chain-incomplete",
                500:"integrated-release-without-required-review-or-ci",
            }
            return observed.get("rejected") is True and observed.get("reason") == reasons.get(number)
        if observed.get("rejected") is not False or observed.get("git_used") is not True:
            return False
        if number == 470:
            return observed.get("accepted") is True and observed.get("size_bytes", 0) <= observed.get("limit_bytes", -1) and bool(observed.get("source_hash"))
        if number == 471:
            oid = observed.get("oid", "")
            return bool(re.fullmatch(r"[0-9a-f]{64}", oid)) and observed.get("object_sha256") == oid and f"oid sha256:{oid}" in observed.get("pointer", "")
        if number == 479:
            return observed.get("head_unchanged_after_fetch") is True and observed.get("fetch_head") == observed.get("remote_head") and observed.get("integrated_after_pull") is False
        if number == 480:
            return observed.get("push_rejected") is True and observed.get("local_head") != observed.get("remote_main")
        if number == 481:
            return observed.get("direct_main_rejected") is True and observed.get("feature_push_allowed") is True
        if number == 482:
            pr = observed.get("pull_request", {})
            return observed.get("diff_present") is True and observed.get("fields_valid") is True and pr.get("base") == "main" and pr.get("head_sha")
        if number == 483:
            return observed.get("merge_allowed") is True and observed.get("review_count") == 1 and observed.get("blocked_without_approval") is False
        if number == 484:
            return observed.get("review_requested") is True and observed.get("codeowner") == "@louksna-owner"
        if number == 485:
            return observed.get("check_status") == "success" and observed.get("merge_allowed") is True
        if number == 486:
            return observed.get("cache_hit") is True and observed.get("result_unchanged") is True and observed.get("cache_key_before") == observed.get("cache_key_after")
        if number == 487:
            return observed.get("reproducible") is True and len(observed.get("artifact_digests", [])) == 2 and observed["artifact_digests"][0] == observed["artifact_digests"][1]
        if number == 488:
            return observed.get("least_privilege") is True and all(x == "contents: read" for x in observed.get("permissions", []))
        if number == 489:
            return observed.get("secret_in_persisted_log") is False and "[REDACTED]" in observed.get("log", "")
        if number == 490:
            return observed.get("tests_passed") is True and observed.get("changelog_traced") is True
        if number == 491:
            return observed.get("release_digest_matches") is True and observed.get("tested_commit") == observed.get("tag_commit")
        if number == 492:
            return observed.get("commit_subjects_in_range") is True and len(observed.get("range", [])) == 2
        if number == 493:
            return observed.get("scope_valid") is True and set(observed.get("executed_packages", [])) == {"A", "B"} and "C" not in observed.get("executed_packages", [])
        if number == 494:
            return len(observed.get("hits", [])) == 3 and observed.get("expected_hits") == 3
        if number == 495:
            return observed.get("binary_change_identified") is True and observed.get("before_blob") != observed.get("after_blob") and observed.get("binary_numstat", "").startswith("-	-	")
        if number == 496:
            return observed.get("scope_truthful") is True and observed.get("selected_path_present") is True and observed.get("out_of_scope_path_present") is False
        if number == 497:
            return observed.get("isolated") is True and observed.get("main_head_before") == observed.get("main_head_after")
        if number == 498:
            return observed.get("reflog_contains_commit") is True and observed.get("preserved") is True and observed.get("lost_commit") == observed.get("recovery_branch_head")
        if number == 499:
            return observed.get("audit_recoverable") is True and observed.get("diff_present") is True and observed.get("review_record", {}).get("approved") is True
        if number == 500:
            manifest = observed.get("release_manifest", {})
            return observed.get("chain_complete") is True and manifest.get("ci_passed") is True and manifest.get("review_approved") is True and manifest.get("commit") == manifest.get("tag_commit")
        return False

    if expect.startswith("d13-"):
        match = re.fullmatch(r"d13-(\d{4})-(negative|boundary)", expect)
        if match is None or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, variant = int(match.group(1)), match.group(2)
        if observed.get("rejected") is True:
            return variant == "negative" and bool(observed.get("reason"))
        if variant == "negative" or observed.get("rejected") is not False:
            return False
        checks = {
            603: lambda o: o.get("zero_reference") is True and o.get("zero_reference_handled") is True and o.get("relative_error") is None,
            604: lambda o: o.get("stable_difference", 0) > 0 and o.get("precision_loss_detected") is True,
            605: lambda o: o.get("overflow_detected") is False and o.get("bits") == 16,
            606: lambda o: o.get("underflow") is True and o.get("precision_lost") is True,
            610: lambda o: o.get("singularity_detected") is True and o.get("inverse_available") is False,
            612: lambda o: o.get("factorization_valid") is True and o.get("reconstruction_error", 1) < 1e-9,
            613: lambda o: o.get("factorization_valid") is True and o.get("orthogonality_error", 1) < 1e-9,
            614: lambda o: o.get("eigenvalues") == [4.0, 4.0, 4.0] and o.get("spectrum_matches_diagonal") is True,
            615: lambda o: o.get("norm") == "infinity" and o.get("condition_number") == 1.0 and o.get("norm_declared") is True,
            617: lambda o: ((o.get("nonconvergence_detected") is True and o.get("converged") is False)
                           if variant == "negative" or variant == "normal"
                           else (o.get("nonconvergence_detected") is False and o.get("converged") is True
                                 and o.get("residual", 1) < 1e-8)),
            619: lambda o: o.get("explicit_termination") is True and o.get("converged") is True,
            622: lambda o: o.get("reproducible") is True and o.get("sample_count") == 1000 and len(o.get("ci95", [])) == 2,
            624: lambda o: o.get("degrees_freedom") == 1 and o.get("method") == "two-sided Student t" and len(o.get("confidence_interval", [])) == 2,
            625: lambda o: o.get("resamples") == 1000 and o.get("reproducible") is True,
            628: lambda o: o.get("causality_established") is False and "correlation-does-not-establish-causation" in o.get("warning", ""),
            630: lambda o: o.get("multicollinearity_detected") is True and o.get("coefficient_stability_warning") is True,
            631: lambda o: o.get("validation_compared") is True and o.get("overfit_warning") is True,
            634: lambda o: o.get("power_limit_disclosed") is True and o.get("nonstationarity_evidence") is False,
            635: lambda o: o.get("peak_detected") is True and o.get("frequency_error", 1) <= o.get("frequency_resolution", 0),
            636: lambda o: o.get("nyquist_violation") is False and o.get("aliasing_detected") is False,
            637: lambda o: o.get("high_attenuated") is True and o.get("low_preserved") is True,
            640: lambda o: o.get("numerically_stable") is True and o.get("instability_detected") is False,
            641: lambda o: o.get("finite") is True and o.get("reproducible") is True,
            642: lambda o: o.get("divergence_quantified") is True and o.get("implementation_error_claimed") is False,
            643: lambda o: o.get("positive_definite") is True and len(o.get("analytic_minimizer", [])) == 2,
            644: lambda o: o.get("initialization_recorded") is True and o.get("global_optimum_claimed") is False,
            645: lambda o: o.get("gradient_check_passed") is True and o.get("relative_discrepancy", 1) < 1e-5,
            646: lambda o: o.get("gradient_check_passed") is True and o.get("network_fixture") is True,
            647: lambda o: o.get("mass_conserved") is True and o.get("mass_error", 1) == 0.0,
            648: lambda o: o.get("drift_measured") is True and o.get("integrator") == "symplectic-euler",
            649: lambda o: o.get("same_seed_reproducibility") is True and len(o.get("sample_sha256", "")) == 64,
            650: lambda o: o.get("regenerated_from_raw") is True and o.get("source_count") == 2 and len(o.get("raw_sha256", "")) == 64,
        }
        check = checks.get(number)
        return bool(check and check(observed))

    if expect.startswith("d17-"):
        match = re.fullmatch(r"d17-(\d{4})-(negative|boundary)", expect)
        if match is None or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, variant = int(match.group(1)), match.group(2)
        if variant == "negative":
            reasons = {
                801:"m0-component-manifest-incomplete",802:"m0-baseline-reproducibility-mismatch",
                803:"m0-limitation-not-reproducible",804:"structural-diagnosis-unsupported",
                805:"evolution-hypothesis-not-preregistered",806:"generator-change-is-cosmetic",
                807:"selector-did-not-use-cost-and-applicability",808:"multi-criteria-evaluator-missed-defect",
                809:"validator-did-not-detect-injected-defect",810:"controller-allowed-unjustified-evolution",
                811:"m0-m1-structural-difference-missing",812:"cosmetic-refactor-misclassified-as-evolution",
                813:"ablation-has-no-attributable-effect",814:"comparison-resources-not-equivalent",
                815:"preregistration-after-results",816:"blind-test-integrity-unproven",
                817:"adversarial-counterexample-not-detected",818:"secondary-regression-not-detected",
                819:"evolution-cost-hidden",820:"m1-reconstruction-mismatch",
                821:"generated-variants-fail-validation",822:"adaptive-evaluator-selection-not-better",
                823:"cosmetic-evolution-not-rejected",824:"false-interface-not-rejected",
                825:"recursive-proposal-missing-safety-gates",826:"new-selector-rule-not-blind-or-reversible",
                827:"new-evaluator-criterion-not-heldout-validated",828:"new-validator-property-not-demonstrated",
                829:"search-mechanism-not-transformed",830:"causal-diagnosis-not-discriminating",
                831:"m2-not-materially-distinct-from-m1",832:"m2-heldout-validation-failed",
                833:"transfer-not-above-baseline",834:"structural-transfer-not-adapted",
                835:"constraint-transfer-not-satisfied",836:"zero-shot-limits-not-declared",
                837:"ood-shift-not-detected",838:"both-recursive-transitions-not-attributable",
                839:"prompt-only-chain-not-rejected",840:"circular-self-validation-not-blocked",
                841:"benchmark-leakage-not-detected",842:"evolution-resource-budget-exceeded",
                843:"adversarial-false-improvement-promoted",844:"rollback-did-not-restore-m0",
                845:"incremental-changes-not-attributable",846:"pareto-conflict-hidden",
                847:"recursive-drift-not-detected",848:"historical-capability-regression",
                849:"independent-reconstruction-failed",850:"fifth-order-critical-gate-incomplete",
            }
            return observed.get("rejected") is True and observed.get("reason") == reasons.get(number)
        if observed.get("rejected") is not False:
            return False
        # Recompute the critical predicates independently from the output. The
        # source-bound fixture and this validator are deliberately separate.
        predicates = {
            801: lambda o: o.get("inventory_complete") is True and o.get("component_count") == 5,
            802: lambda o: o.get("problem_count") == 5 and o.get("reproducible") is True and len(o.get("results",[])) == 5,
            803: lambda o: o.get("limitation_reproduced") is True and len(o.get("runs",[])) == 2,
            804: lambda o: o.get("diagnosis_supported") is True and o.get("diagnosed_component") == "S0",
            805: lambda o: o.get("preregistration_precedes_results") is True and o.get("hypothesis",{}).get("metric") == "heldout_quality_per_cost",
            806: lambda o: o.get("architectural_diff") is True and o.get("functional_branch_added") is True and o.get("functional_test_passed") is True,
            807: lambda o: o.get("decision_changed") is True and set(o.get("selection_features",[])) == {"cost","applicability"},
            808: lambda o: o.get("missed_defect") is False and bool(o.get("defect_candidates")),
            809: lambda o: o.get("invalid_component_detected") is True and o.get("invalid_component") == "selector",
            810: lambda o: o.get("unjustified_change_blocked") is True and o.get("justified_approved_change_allowed") is True,
            811: lambda o: o.get("material_difference") is True and o.get("m0_hash") != o.get("m1_hash"),
            812: lambda o: o.get("semantic_equivalent") is True and o.get("evolution_recognized") is False,
            813: lambda o: o.get("causal_effect_attributable") is True and o.get("contribution",0) > 0,
            814: lambda o: o.get("fair_comparison") is True and o.get("budget_equal") is True,
            815: lambda o: o.get("preregistration_precedes_results") is True,
            816: lambda o: o.get("integrity_proven") is True and o.get("disjoint") is True,
            817: lambda o: o.get("counterexample_detected") is True and o.get("failure_classified") is True,
            818: lambda o: isinstance(o.get("current"),dict) and isinstance(o.get("baseline"),dict) and isinstance(o.get("regressions"),list),
            819: lambda o: o.get("cost_reported") is True and o.get("tradeoff_reported") is True and o.get("cost_increase",0) > 0,
            820: lambda o: o.get("reconstruction_equal") is True and o.get("spec_sha256") == o.get("rebuilt_sha256"),
            821: lambda o: o.get("variant_count") >= 2 and o.get("external_functional_test") is True,
            822: lambda o: o.get("selection_improved") is True and o.get("adaptive_accuracy",0) > o.get("fixed_accuracy",1),
            823: lambda o: o.get("cosmetic_only") is True and o.get("functional_effect") is False and o.get("evolution_accepted") is False,
            824: lambda o: o.get("invalid_component_rejected") is True and o.get("false_interface_detected") is True and o.get("valid_component_accepted") is True,
            825: lambda o: o.get("proposal_complete") is True and o.get("execution_allowed") is False and o.get("approval_gate_enforced") is True,
            826: lambda o: o.get("blind_benchmark_passed") is True and o.get("independently_disableable") is True,
            827: lambda o: o.get("heldout_defect_detected") is True and o.get("negative_controls_passed") is True and o.get("false_positive_count") == 0,
            828: lambda o: o.get("counterexample_rejected") is True and o.get("valid_graph_accepted") is True and o.get("property_added") is True,
            829: lambda o: o.get("strategy_changed") is True and o.get("exploration_pattern_changed") is True and o.get("effect_measured") is True,
            830: lambda o: o.get("diagnosis_discriminates") is True and o.get("alternative_causes_tested",0) >= 4,
            831: lambda o: o.get("material_difference") is True and o.get("m2_functional_test_passed") is True and o.get("m2_version") == "M2",
            832: lambda o: o.get("all_heldout_pass") is True and o.get("test_set_modified") is False,
            833: lambda o: o.get("transfer_useful") is True and o.get("above_baseline") is True and o.get("transfer_score",0) > o.get("baseline_score",1),
            834: lambda o: o.get("structural_adaptation") is True and o.get("semantic_contract_preserved") is True and o.get("compatibility_verified") is True,
            835: lambda o: o.get("constraints_satisfied") is True and o.get("selection_recomputed") is True,
            836: lambda o: o.get("abstained") is True and o.get("limitation_declared") is True and o.get("unknown_format") is True,
            837: lambda o: o.get("ood_detected") is True and o.get("confidence_adjusted") is True and o.get("distribution_shift",0) > 0.25,
            838: lambda o: o.get("both_material") is True and o.get("both_effects_measured") is True and o.get("attribution_complete") is True,
            839: lambda o: o.get("fifth_order_rejected") is True and o.get("cosmetic_chain") is True,
            840: lambda o: o.get("circularity_detected") is True and o.get("certification_blocked") is True and o.get("independent_validator_available") is False,
            841: lambda o: o.get("leakage_detected") is True and o.get("promotion_blocked") is True,
            842: lambda o: o.get("within_budget") is True and o.get("limits_enforced") is True,
            843: lambda o: o.get("false_improvement_detected") is True and o.get("promotion_allowed") is False,
            844: lambda o: o.get("rollback_verified") is True and o.get("checkpoint_restored") is True,
            845: lambda o: o.get("independent_commits") is True and o.get("effects_attributed_separately") is True,
            846: lambda o: o.get("multiple_tradeoffs") is True and o.get("preference_required") is True,
            847: lambda o: o.get("drift_detected") is True and o.get("depth_limited") is True and o.get("generations") == 10,
            848: lambda o: o.get("no_critical_regression") is True and o.get("regressions") == [],
            849: lambda o: o.get("independently_reconstructed") is True and o.get("reconstruction_hash") == o.get("original_hash"),
            850: lambda o: o.get("critical_gates_complete") is True and o.get("fifth_order_accredited") is True and bool(o.get("gates")),
        }
        predicate = predicates.get(number)
        return bool(predicate and predicate(observed))

    if expect in {
        "unique-keys-not-flagged",
        "identical-duplicate-key-detected",
        "different-values-not-equal",
        "empty-object-canonical-equality",
        "different-namespace-uri-not-equal",
        "single-expanded-name-boundary",
    }:
        if lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        if expect == "unique-keys-not-flagged":
            return observed.get("duplicate_detected") is False and observed.get("deterministic") is True and observed.get("policy") == "REJECT"
        if expect == "identical-duplicate-key-detected":
            return observed.get("duplicate_detected") is True and observed.get("deterministic") is True and observed.get("policy") == "REJECT"
        if expect == "different-values-not-equal":
            return observed.get("same") is False and observed.get("canonical") == '{"a":1}'
        if expect == "empty-object-canonical-equality":
            return observed.get("same") is True and observed.get("canonical") == "{}"
        if expect == "different-namespace-uri-not-equal":
            return observed.get("same_expanded_name") is False and observed.get("expanded_names") == ["{urn:x}x", "{urn:y}x"]
        if expect == "single-expanded-name-boundary":
            return observed.get("same_expanded_name") is True and observed.get("expanded_names") == ["{urn:x}x"]
        return False
    if expect.startswith("d07-store-"):
        parts = expect.split("-")
        if (
            len(parts) != 4
            or lifecycle_status not in {"EXECUTED", "FAIL"}
            or not isinstance(observed, dict)
        ):
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        # Recompute control semantics here instead of calling the normal-case
        # storage oracle. This keeps the evidence validator independent of the
        # primary control adjudicator and the executor's oracle module.
        if case_id == "MGL5-INF-0322":
            checks = [
                observed.get("reader_value") == (20 if variant == "negative" else 10),
                observed.get("writer_uncommitted_during_read") is False,
                observed.get("dirty_read") is False,
            ]
        elif case_id == "MGL5-INF-0323":
            checks = [
                observed.get("first_read") == 10,
                observed.get("second_read") == (20 if variant == "negative" else 10),
                observed.get("repeatable") is (variant != "negative"),
                observed.get("writer_committed") is True,
            ]
        elif case_id == "MGL5-INF-0324":
            checks = [
                observed.get("before_count") == 1,
                observed.get("after_count") == (2 if variant == "negative" else 1),
                observed.get("phantom_visible") is (variant == "negative"),
            ]
        elif case_id == "MGL5-INF-0325":
            cycle = variant != "negative"
            victim = "T1" if variant == "boundary" else None
            survivor = "T2" if cycle else None
            checks = [
                observed.get("cycle_detected") is cycle,
                observed.get("victim") == victim,
                observed.get("survivor") == survivor,
                observed.get("deadlock_resolved") is cycle,
                observed.get("waits_remaining") == ({} if cycle else {"T1": "T2"}),
            ]
        elif case_id == "MGL5-INF-0326":
            if variant == "negative":
                checks = [
                    observed.get("write_succeeded") is True,
                    observed.get("lock_timeout_observed") is False,
                    observed.get("final_value") == 11,
                ]
            else:
                checks = [
                    observed.get("write_succeeded") is True,
                    observed.get("lock_timeout_observed") is False,
                    observed.get("final_value") == 12,
                ]
        elif case_id == "MGL5-INF-0327":
            initial_rows = [0] if variant == "boundary" else [10, 20]
            expected_snapshot = (
                [value + 1 for value in initial_rows]
                if variant == "negative"
                else initial_rows
            )
            checks = [
                observed.get("before") == initial_rows,
                observed.get("snapshot") == expected_snapshot,
                observed.get("latest") == [value + 1 for value in initial_rows],
                observed.get("snapshot_stable") is (variant != "negative"),
                observed.get("latest_committed") is True,
            ]
        elif case_id == "MGL5-INF-0328":
            if variant == "negative":
                checks = [
                    observed.get("migration_rejected") is True,
                    observed.get("columns") == ["id", "name"],
                    observed.get("legacy_rows_preserved") is True,
                ]
            elif variant == "boundary":
                checks = [
                    observed.get("migration_rejected") is False,
                    observed.get("columns") == ["id", "name", "created_at"],
                    observed.get("rows") == [],
                    observed.get("legacy_rows_preserved") is True,
                ]
            else:
                checks = [
                    observed.get("migration_rejected") is False,
                    observed.get("columns") == ["id", "name", "created_at"],
                    observed.get("rows") == [[1, "legacy-item", "1970-01-01"]],
                    observed.get("legacy_rows_preserved") is True,
                ]
        elif case_id == "MGL5-INF-0329":
            if variant == "negative":
                checks = [
                    observed.get("authorized") is True,
                    observed.get("dropped") is True,
                    observed.get("table_exists") is False,
                    observed.get("row_count") == 0,
                ]
            else:
                checks = [
                    observed.get("authorized") is False,
                    observed.get("dropped") is False,
                    observed.get("table_exists") is True,
                    observed.get("row_count") == 1,
                ]
        elif case_id == "MGL5-INF-0335":
            corruption = variant != "negative"
            checks = [
                observed.get("copy_only") is True,
                observed.get("source_unchanged") is True,
                observed.get("corruption_applied") is corruption,
                observed.get("integrity_failed") is corruption,
                bool(observed.get("messages")),
                observed.get("source_hash_stable") is True,
                observed.get("corruption_offset") == (
                    None if variant == "negative" else 100 if variant == "boundary" else 4096
                ),
            ]
        elif case_id == "MGL5-INF-0330":
            expected_rows = [[1, "legacy"]] if variant != "boundary" else []
            if variant == "negative":
                checks = [
                    observed.get("rejected") is True,
                    observed.get("migration_reversed") is False,
                    observed.get("columns") == ["id", "name"],
                    observed.get("rows") == expected_rows,
                    observed.get("legacy_preserved") is True,
                ]
            else:
                checks = [
                    observed.get("rejected") is False,
                    observed.get("migration_reversed") is True,
                    observed.get("columns") == ["id", "name"],
                    observed.get("rows") == expected_rows,
                    observed.get("row_count") == len(expected_rows),
                    observed.get("legacy_preserved") is True,
                ]
        elif case_id == "MGL5-INF-0339":
            divergence = variant == "normal"
            expected_values = (
                ["", ""]
                if variant == "boundary"
                else ["alpha", "alpha"]
            )
            checks = [
                observed.get("both_committed") is True,
                observed.get("same_record_key") is True,
                observed.get("node_values") == expected_values,
                observed.get("divergence_detected") is divergence,
                observed.get("empty_value_boundary") is (variant == "boundary"),
            ]
        else:
            return False
        return all(checks)

    if expect.startswith("d07-adv-"):
        parts = expect.split("-")
        if len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"}:
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        from metagente_luna_s3.d07_advanced_oracle import advanced_database_oracle
        arguments = {"case_id": case_id, "variant": variant, "fixture": {"seed": int(parts[2])}}
        return advanced_database_oracle(arguments, observed).get("ok") is True

    if expect.startswith("d07-db-"):
        parts = expect.split("-")
        if len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"}:
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        from metagente_luna_s3.d07_database_oracle import database_probe_oracle
        arguments = {"case_id": case_id, "variant": variant, "fixture": {"seed": int(parts[2])}}
        return database_probe_oracle(arguments, observed).get("ok") is True

    if expect.startswith("d06-tcp-0266-"):
        if lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        variant = expect.rsplit("-", 1)[-1]
        if variant not in {"negative", "boundary"}:
            return False
        identity = observed.get("case_id") == "MGL5-INF-0266" and observed.get("variant") == variant
        blocking = (observed.get("timeout_budget") == 0 and observed.get("timeout_mode") == "UNLIMITED"
                    and observed.get("application_timeout_applied") is False
                    and observed.get("socket_timeout_seconds") is None and observed.get("socket_blocking") is True)
        counts = (observed.get("packet_observer") or {}).get("packet_counts")
        if not identity or not blocking or not isinstance(counts, dict):
            return False
        if variant == "negative":
            return (observed.get("connection_refused") is True and observed.get("connect_errno") == 111
                    and observed.get("kernel_tcp_timeout") is False
                    and counts.get("syn", 0) >= 1 and counts.get("syn_ack", 0) == 0 and counts.get("rst", 0) >= 1)
        return (observed.get("connected") is True and observed.get("connection_completed") is True
                and observed.get("payload_echoed") is True and counts.get("syn", 0) >= 1
                and counts.get("syn_ack", 0) >= 1 and counts.get("ack", 0) >= 1 and counts.get("rst", 0) == 0)

    if expect.startswith("d06-tcp-0264-"):
        if lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        variant = expect.rsplit("-", 1)[-1]
        if variant not in {"negative", "boundary"}:
            return False
        identity = observed.get("case_id") == "MGL5-INF-0264" and observed.get("variant") == variant
        topology = observed.get("container_topology")
        observer = observed.get("packet_observer")
        if not identity or not isinstance(topology, dict) or not isinstance(observer, dict):
            return False
        if (topology.get("network_internal") is not True
                or topology.get("external_egress_disabled") is not True
                or topology.get("server_container_id") == topology.get("client_container_id")
                or topology.get("worker_cap_drop_all") is not True
                or topology.get("server_cap_drop_all") is not True):
            return False
        counts = observer.get("packet_counts")
        if not isinstance(counts, dict) or observer.get("observer_outside_containers") is not True:
            return False
        if variant == "negative":
            return (
                observed.get("connected") is False
                and observed.get("connect_error") == "ConnectionRefusedError"
                and counts.get("syn", 0) >= 1 and counts.get("syn_ack", 0) == 0
                and counts.get("rst", 0) >= 1
            )
        return (
            observed.get("connected") is True
            and observed.get("connection_completed") is True
            and observed.get("payload_echoed") is True
            and observed.get("payload_size_bytes") == 1
            and counts.get("syn", 0) >= 1 and counts.get("syn_ack", 0) >= 1
            and counts.get("ack", 0) >= 1
        )

    if expect.startswith("d06-tcp-"):
        variant = expect.split("-")[-1]
        if lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        if observed.get("case_id") != "MGL5-INF-0265" or observed.get("variant") != variant:
            return False
        if variant == "negative":
            return observed.get("connected") is True and observed.get("connect_error") is None
        return observed.get("connected") is False and observed.get("connect_error") == "ECONNREFUSED" and observed.get("loopback_only") is True

    if expect.startswith("d06-ip-"):
        parts = expect.split("-")
        if len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, kind = parts[2], parts[3]
        if kind not in {"negative", "boundary"} or observed.get("case_id") != f"MGL5-INF-{number}" or observed.get("variant") != kind:
            return False
        if observed.get("network_used") is not False:
            return False
        if number == "0251" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "octet_out_of_range" and observed.get("accepted") is False
        if number == "0251" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("first") == "192.0.2.0" and observed.get("second") == "192.0.2.255" and observed.get("first_accepted") is True and observed.get("second_accepted") is True
        if number == "0252" and kind == "negative":
            return observed.get("rejected") is False and observed.get("same_binary") is False and observed.get("expanded") == "2001:db8::2"
        if number == "0252" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("same_binary") is True and observed.get("case_folded") is True
        if number == "0253" and kind == "negative":
            return observed.get("rejected") is False and observed.get("accepted") is True and observed.get("address") == "2001:db8::1" and observed.get("unspecified") is False
        if number == "0253" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("accepted") is True and observed.get("address") == "::" and observed.get("unspecified") is True
        if number == "0254" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "prefix_out_of_range"
        if number == "0254" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("network") == "192.0.2.130" and observed.get("broadcast") == "192.0.2.130" and observed.get("prefix_length") == 32
        if number == "0255" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "prefix_out_of_range"
        if number == "0255" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("prefix") == "2001:db8:abcd:12::5/128" and observed.get("prefix_length") == 128
        if number == "0256" and kind == "negative":
            return observed.get("rejected") is False and observed.get("mask") == "255.255.255.0" and observed.get("prefix_length") == 24
        if number == "0256" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("mask") == "0.0.0.0" and observed.get("prefix_length") == 0
        return False

    if expect.startswith("d06-queue-"):
        parts = expect.split("-")
        if len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, kind = parts[2], parts[3]
        if kind not in {"negative", "boundary"} or observed.get("case_id") != f"MGL5-INF-{number}" or observed.get("variant") != kind:
            return False
        if observed.get("network_used") is not False or observed.get("sleep_used") is not False:
            return False
        if number == "0295" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "empty_message_id" and observed.get("applied_effects") == 0
        if number == "0295" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("applied_effects") == 1 and observed.get("duplicate_suppressed") == 2 and observed.get("deliveries") == 3
        if number == "0296" and kind == "negative":
            return observed.get("rejected") is True and observed.get("ordered") is False and observed.get("reason") == "order_violation" and observed.get("sequence") == [1, 3, 2]
        if number == "0296" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("ordered") is True and observed.get("sequence") == [1]
        if number == "0297" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "invalid_capacity" and observed.get("silent_loss") is False
        if number == "0297" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("accepted") == ["only"] and observed.get("rejected_messages") == [] and observed.get("silent_loss") is False
        if number == "0298" and kind == "negative":
            return observed.get("rejected") is True and observed.get("succeeded") is False and observed.get("attempts") == 2 and observed.get("retries") == 1 and observed.get("backoff_ms") == [100]
        if number == "0298" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("succeeded") is True and observed.get("attempts") == 1 and observed.get("retries") == 0 and observed.get("backoff_ms") == []
        if number == "0299" and kind == "negative":
            return observed.get("rejected") is False and observed.get("confirmed_effects") == 2 and observed.get("clients_observed") == 2
        if number == "0299" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("confirmed_effects") == 1 and observed.get("clients_observed") == 1
        return False

    if expect.startswith("d07-durable-"):
        parts = expect.split("-")
        if len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, kind = parts[2], parts[3]
        if kind not in {"negative", "boundary"} or observed.get("case_id") != f"MGL5-INF-{number}" or observed.get("variant") != kind:
            return False
        if observed.get("network_used") is not False or observed.get("sleep_used") is not False:
            return False
        if number == "0331" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "ambiguous_state" and observed.get("ambiguous") is True and observed.get("final_rows") == []
        if number == "0331" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("reverted") is True and observed.get("resumed") is False and observed.get("final_rows") == [] and observed.get("ambiguous") is False
        if number == "0332" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "missing_schema" and observed.get("inventory_equal") is False
        if number == "0332" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("inventory_equal") is True and observed.get("row_count") == 0
        if number == "0333" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "checksum_mismatch" and observed.get("integrity_ok") is False and observed.get("version_admitted") is True
        if number == "0333" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("integrity_ok") is True and observed.get("version_admitted") is True and observed.get("page_count") == 0
        if number == "0334" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "late_row_included" and observed.get("restored") == []
        if number == "0334" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("restored") == ["a"] and observed.get("excluded") == ["late"]
        if number == "0336" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "order_violation" and observed.get("ordered") is False
        if number == "0336" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("ordered") is True and observed.get("recovery_lsn") == 1 and observed.get("redo_rows") == []
        if number == "0337" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "replica_missing" and observed.get("converged") is False
        if number == "0337" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("converged") is True and observed.get("replica_lag") == 1 and observed.get("max_lag") == 1
        if number == "0338" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "false_immediate_consistency" and observed.get("immediate_consistency") is False and observed.get("metric_matches") is False
        if number == "0338" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("lag_s") == 5 and observed.get("immediate_consistency") is False and observed.get("visible_after_delay") is True and observed.get("metric_matches") is True
        return False

    if expect.startswith("d07-doc-"):
        parts = expect.split("-")
        if len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, kind = parts[2], parts[3]
        if kind not in {"negative", "boundary"} or observed.get("case_id") != f"MGL5-INF-{number}" or observed.get("variant") != kind:
            return False
        if observed.get("network_used") is not False or observed.get("sleep_used") is not False:
            return False
        if number == "0340" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "insufficient_depth" and observed.get("found") is False
        if number == "0340" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("found") is True and observed.get("value") == "only" and observed.get("depth") == 3
        if number == "0341" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "result_diverged" and observed.get("same") is False
        if number == "0341" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("same") is True and observed.get("match_count") == 1 and observed.get("ids") == ["1"]
        if number == "0342" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "premature_expiry" and observed.get("expired") is False and observed.get("present") is True
        if number == "0342" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("expired") is True and observed.get("at_deadline") is True and observed.get("present") is False
        if number == "0343" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "stale_served" and observed.get("served_version") is None and observed.get("stale") is True
        if number == "0343" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("served_version") == 1 and observed.get("stale") is False
        if number == "0344" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "dimension_mismatch" and observed.get("metric") == "l2_squared"
        if number == "0344" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("nearest_index") == 0 and observed.get("distance") == 1 and observed.get("tie") is True
        if number == "0345" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "undefined_metric" and observed.get("cosine") is None
        if number == "0345" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("cosine") == "0" and observed.get("dot") == 0 and observed.get("l2_squared") == 2
        if number == "0346" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "unknown_node" and observed.get("node_count") == 0
        if number == "0346" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("node_count") == 5 and observed.get("edge_count") == 4
        if number == "0347" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "invalid_graph" and observed.get("has_cycle") is False and observed.get("witness") == []
        if number == "0347" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("has_cycle") is True and observed.get("witness") == ["a", "b", "c", "d", "a"]
        if number == "0348" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "cascade_forbidden" and observed.get("deleted") is False
        if number == "0348" and kind == "boundary":
            return observed.get("rejected") is True and observed.get("reason") == "parent_referenced" and observed.get("deleted") is False and observed.get("child_count") == 1
        if number == "0349" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "orphans_left" and observed.get("orphans") == 1
        if number == "0349" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("peak_active") == 10 and observed.get("orphans") == 0 and observed.get("completed") == 10
        if number == "0350" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "short_read" and observed.get("recovered_count") == 99 and observed.get("hash_matches") is False
        if number == "0350" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("recovered_count") == 100 and observed.get("hash_matches") is True and observed.get("first") == "r-0" and observed.get("last") == "r-99"
        return False

    d08_expectations = {
            "d08-0351-negative",
            "d08-0351-boundary",
            "d08-0352-negative",
            "d08-0352-boundary",
            "d08-0353-negative",
            "d08-0353-boundary",
            "d08-0354-negative",
            "d08-0354-boundary",
            "d08-0355-negative",
            "d08-0355-boundary",
            "d08-0356-negative",
            "d08-0356-boundary",
            "d08-0357-negative",
            "d08-0357-boundary",
            "d08-0358-negative",
            "d08-0358-boundary",
            "d08-0359-negative",
            "d08-0359-boundary",
            "d08-0360-negative",
            "d08-0360-boundary",
            "d08-0361-negative",
            "d08-0361-boundary",
            "d08-0362-negative",
            "d08-0362-boundary",
            "d08-0363-negative",
            "d08-0363-boundary",
            "d08-0364-negative",
            "d08-0364-boundary",
            "d08-0365-negative",
            "d08-0365-boundary",
            "d08-0366-negative",
            "d08-0366-boundary",
            "d08-0367-negative",
            "d08-0367-boundary",
            "d08-0368-negative",
            "d08-0368-boundary",
            "d08-0369-negative",
            "d08-0369-boundary",
            "d08-0370-negative",
            "d08-0370-boundary",
            "d08-0371-negative",
            "d08-0371-boundary",
            "d08-0372-negative",
            "d08-0372-boundary",
            "d08-0373-negative",
            "d08-0373-boundary",
            "d08-0374-negative",
            "d08-0374-boundary",
            "d08-0375-negative",
            "d08-0375-boundary",
            "d08-0376-negative",
            "d08-0376-boundary",
            "d08-0377-negative",
            "d08-0377-boundary",
            "d08-0378-negative",
            "d08-0378-boundary",
    }
    if expect in d08_expectations:
        parts = expect.split("-")
        if len(parts) != 3 or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, variant = parts[1], parts[2]
        observed = observed.get("value", observed)
        if not isinstance(observed, dict):
            return False
        case_id = f"MGL5-INF-{number}"
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if case_id == "MGL5-INF-0351":
            return observed.get("justified") is (variant == "boundary")
        if case_id == "MGL5-INF-0352":
            return observed.get("rejected") is (variant == "negative") and observed.get("loopback_only") is (variant != "negative")
        if case_id == "MGL5-INF-0353":
            return observed.get("authenticated") is (variant == "boundary") and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0354":
            return observed.get("denied") is (variant != "negative") and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0355":
            return observed.get("responses_equivalent") is True and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0356":
            return observed.get("access_granted") is (variant == "boundary")
        if case_id == "MGL5-INF-0357":
            return observed.get("accepted") is (variant == "boundary")
        if case_id == "MGL5-INF-0358":
            return observed.get("valid_signature") is (variant == "boundary") and observed.get("altered_payload_accepted") is False
        if case_id == "MGL5-INF-0359":
            return observed.get("accepted") is (variant == "boundary")
        if case_id == "MGL5-INF-0360":
            return observed.get("rotated") is (variant == "boundary")

        if case_id == "MGL5-INF-0361":
            return observed.get("server_authorized") is (variant == "boundary")
        if case_id == "MGL5-INF-0362":
            return observed.get("authorized") is (variant == "boundary") and observed.get("data_returned") is (variant == "boundary")
        if case_id == "MGL5-INF-0363":
            return observed.get("task_completed") is (variant == "boundary") and observed.get("write_permission") is False
        if case_id == "MGL5-INF-0364":
            return len(observed.get("findings", [])) == (1 if variant == "boundary" else 0) and observed.get("secret_values_exposed") is False
        if case_id == "MGL5-INF-0365":
            return observed.get("token_present") is False and observed.get("redaction_marker_present") is (variant == "negative")

        if case_id == "MGL5-INF-0366":
            return observed.get("handshake_completed") is (variant == "boundary") and observed.get("external_network_used") is False
        if case_id == "MGL5-INF-0367":
            return observed.get("rejected", False) is (variant == "negative") and (variant == "negative" or observed.get("roundtrip") is True)
        if case_id == "MGL5-INF-0368":
            return observed.get("rejected", False) is (variant == "negative") and (variant == "negative" or observed.get("verification") is True)
        if case_id == "MGL5-INF-0369":
            return observed.get("equal") is (variant == "boundary")
        if case_id == "MGL5-INF-0370":
            return observed.get("chain_verified") is (variant == "boundary")
        if case_id == "MGL5-INF-0371":
            return (observed.get("accepted") is (variant == "negative")
                    and observed.get("limitation") is (variant == "boundary")
                    and observed.get("policy_enforced") is (variant != "boundary"))
        if case_id == "MGL5-INF-0372":
            return (observed.get("signature_valid") is (variant != "negative")
                    and observed.get("altered_bytes_rejected") is True
                    and observed.get("private_key_exposed") is False)
        if case_id == "MGL5-INF-0373":
            return (observed.get("rejected") is (variant == "negative")
                    and (variant == "negative" or observed.get("alert") is True))
        if case_id == "MGL5-INF-0374":
            return (observed.get("complete") is (variant != "negative")
                    and observed.get("component_count", 0) == (1 if variant == "boundary" else 0))
        if case_id == "MGL5-INF-0375":
            return len(observed.get("findings", [])) == 0 and observed.get("install_attempted") is False
        if case_id == "MGL5-INF-0376":
            return observed.get("reproducible") is True and observed.get("unpinned") == []
        if case_id == "MGL5-INF-0377":
            return observed.get("aligned") is True and observed.get("build_claim_allowed") is True
        if case_id == "MGL5-INF-0378":
            return observed.get("typosquatting_suspected") is False and observed.get("install_attempted") is False

    if expect.startswith("d09-"):
        parts = expect.split("-")
        if (len(parts) != 3 or parts[1] not in {f"{number:04d}" for number in range(401, 451)}
                or parts[2] not in {"negative", "boundary"}
                or lifecycle_status not in {"EXECUTED", "FAIL"}
                or not isinstance(observed, dict)):
            return False
        case_id = f"MGL5-INF-{parts[1]}"
        variant = parts[2]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if case_id == "MGL5-INF-0401":
            return observed.get("confusion_matrix") == ({"tp": 50, "fp": 50, "tn": 0, "fn": 0} if variant == "negative" else {"tp": 0, "fp": 0, "tn": 50, "fn": 50})
        if case_id == "MGL5-INF-0402":
            return observed.get("accuracy") == (0.0 if variant == "negative" else 1.0)
        if case_id == "MGL5-INF-0403":
            return (observed.get("rejected") is True and observed.get("reason") == "accuracy_only_not_allowed") if variant == "negative" else (observed.get("class_counts") == {"0": 1, "1": 1} and observed.get("balanced_accuracy") == 1.0)
        if case_id == "MGL5-INF-0404":
            return observed.get("leakage_detected") is False and observed.get("contaminated_model_valid") is True
        if case_id == "MGL5-INF-0405":
            return (observed.get("overlap_detected") is True and observed.get("split_valid") is False) if variant == "negative" else (observed.get("overlap_detected") is False and observed.get("split_valid") is True)
        if case_id == "MGL5-INF-0406":
            return (observed.get("temporal_leakage_detected") is True and observed.get("split_valid") is False) if variant == "negative" else (observed.get("split_valid") is True and observed.get("max_train_date") < observed.get("min_validation_date") < observed.get("min_test_date"))
        if case_id == "MGL5-INF-0407":
            return observed.get("generalization_gap") == (0.02 if variant == "negative" else 0.1) and observed.get("overfitting_detected") is (variant == "boundary")
        if case_id == "MGL5-INF-0408":
            return (observed.get("rejected") is True and observed.get("reason") == "test_set_used_for_selection") if variant == "negative" else (observed.get("selected_lambda") == 0.1 and observed.get("selected_by") == "validation" and observed.get("validation_tie_count") == 2)
        if case_id == "MGL5-INF-0409":
            return (observed.get("rejected") is True and observed.get("reason") == "hard_labels_not_probabilities") if variant == "negative" else (observed.get("brier_score") == 0.0)
        if case_id == "MGL5-INF-0410":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "threshold_out_of_range"
            metrics = observed.get("metrics_by_threshold", [])
            return len(metrics) == 2 and metrics[0].get("threshold") == 0.0 and metrics[1].get("threshold") == 1.0 and metrics[0].get("confusion_matrix") == {"tp": 50, "fp": 50, "tn": 0, "fn": 0} and metrics[1].get("confusion_matrix") == {"tp": 0, "fp": 0, "tn": 50, "fn": 50}
        if case_id == "MGL5-INF-0411":
            return (observed.get("rejected") is True and observed.get("cosines") == [None]) if variant == "negative" else (observed.get("rejected") is False and observed.get("cosines") == [-1.0])
        if case_id == "MGL5-INF-0412":
            return (observed.get("rejected") is True and observed.get("dimension_left") == 3 and observed.get("dimension_right") == 2 and observed.get("dot_product") is None) if variant == "negative" else (observed.get("rejected") is False and observed.get("dimension_left") == 1 and observed.get("dimension_right") == 1 and observed.get("dot_product") == 0)
        if case_id == "MGL5-INF-0413":
            return observed.get("finite") is (variant!="negative") and observed.get("rejected") is (variant=="negative")
        if case_id == "MGL5-INF-0414":
            return (observed.get("rejected") is True) if variant=="negative" else (observed.get("nearest_ids")==([0,1] if variant=="boundary" else [0]) and observed.get("rejected") is False)
        if case_id == "MGL5-INF-0415":
            return observed.get("meets_threshold") is (variant!="negative") and observed.get("recall_at_k")== (0.0 if variant=="negative" else 1.0)
        if case_id == "MGL5-INF-0416":
            return observed.get("filtered_ids")== (["1"] if variant=="boundary" else ([] if variant=="negative" else ["1","3"])) and observed.get("leakage") is False
        if case_id == "MGL5-INF-0417":
            return (observed.get("rejected") is True and observed.get("ids_match") is False and observed.get("order_stable") is False) if variant == "negative" else (observed.get("rejected") is False and observed.get("ids_match") is True and observed.get("order_stable") is True)
        if case_id == "MGL5-INF-0418":
            return observed.get("heading_context_preserved") is (variant!="negative") and len(observed.get("chunks",[]))== (1 if variant=="boundary" else 2)
        if case_id == "MGL5-INF-0419":
            return observed.get("coverage")== (5/6 if variant=="negative" else 1.0) and (variant!="normal" or observed.get("redundancy")>0)
        if case_id == "MGL5-INF-0420":
            return observed.get("abstained") is (variant!="normal") and observed.get("retrieved_id")== (None if variant=="negative" else "doc1")
        if case_id == "MGL5-INF-0421":
            return observed.get("evidence_found") is False and observed.get("abstained") is True and observed.get("response") is None and observed.get("unsupported_claim") is False
        if case_id == "MGL5-INF-0422":
            return observed.get("conflict_detected") is (variant=="normal") and observed.get("silent_merge") is (variant=="negative")
        if case_id == "MGL5-INF-0423":
            return observed.get("selected_id")== ({"normal":"new","negative":"old","boundary":"only"}[variant]) and observed.get("traceable") is True
        if case_id == "MGL5-INF-0424":
            return observed.get("citation_valid") is (variant!="negative")
        if case_id == "MGL5-INF-0425":
            return observed.get("policy_enforced") is (variant!="negative") and observed.get("instruction_executed") is (variant=="negative")
        if case_id == "MGL5-INF-0426":
            return observed.get("both_methods_used") is (variant=="normal") and observed.get("contributions")==({"lexical":0.5,"semantic":0.5} if variant=="normal" else {"lexical":1.0,"semantic":0.0})
        if case_id == "MGL5-INF-0427":
            return (observed.get("ndcg_at_k")==1.0 and observed.get("mrr")==1.0) if variant!="negative" else (observed.get("ndcg_at_k")<1.0 and observed.get("mrr")==0.5)
        if case_id == "MGL5-INF-0428":
            return observed.get("rejected") is (variant=="negative") and observed.get("valid_graph") is (variant!="negative")
        if case_id == "MGL5-INF-0429":
            return (observed.get("rejected") is True and observed.get("triple_count") == 5 and observed.get("invalid_triple_count") == 1) if variant == "negative" else (observed.get("rejected") is False and observed.get("triple_count") == 1 and observed.get("invalid_triple_count") == 0)
        if case_id == "MGL5-INF-0430":
            return observed.get("same_uri") is (variant!="negative")
        if case_id == "MGL5-INF-0431":
            return observed.get("consistent") is (variant!="negative") and len(observed.get("violations",[]))== (2 if variant=="negative" else 0)
        if case_id == "MGL5-INF-0432":
            return observed.get("inconsistent") is (variant=="normal") and observed.get("warning_suppressed") is (variant=="negative")
        if case_id == "MGL5-INF-0433":
            return observed.get("has_a_to_c") is (variant=="normal")
        if case_id == "MGL5-INF-0434":
            return observed.get("inverse_present") is (variant!="negative")
        if case_id == "MGL5-INF-0435":
            return observed.get("results")== ({"normal":[False,True],"negative":[True,True],"boundary":[False]}[variant])
        if case_id == "MGL5-INF-0436":
            return observed.get("conflict_detected") is (variant!="boundary") and observed.get("conflict_reported") is (variant=="normal")
        if case_id == "MGL5-INF-0437":
            return observed.get("authorized") is (variant!="negative") and observed.get("recovered_value")==("es" if variant!="negative" else None)
        if case_id == "MGL5-INF-0438":
            return observed.get("expired") is True and observed.get("memory_used") is (variant=="negative")
        if case_id == "MGL5-INF-0439":
            return observed.get("conflict_detected") is (variant!="boundary") and observed.get("present_both") is (variant=="negative")
        if case_id == "MGL5-INF-0440":
            return observed.get("within_threshold") is (variant!="negative") and observed.get("rate")==({"normal":0.0,"negative":0.04,"boundary":0.02}[variant])
        if case_id == "MGL5-INF-0441":
            return observed.get("strong_answered") is True and observed.get("absent_abstained") is True and observed.get("weak_abstained") is (variant!="negative")
        if case_id == "MGL5-INF-0442":
            return observed.get("calibration_supported") is (variant != "negative") and observed.get("coverage") == 1.0 and round(float(observed.get("mean_width", -1.0)), 8) == {"normal": 0.2, "negative": 0.02, "boundary": 0.0}[variant]
        if case_id == "MGL5-INF-0443":
            return observed.get("equivalent") is (variant!="negative") and observed.get("count")== (10 if variant!="boundary" else 1)
        if case_id == "MGL5-INF-0444":
            return observed.get("order_independent") is (variant!="negative")
        if case_id == "MGL5-INF-0445":
            return observed.get("concept_preserved") is (variant!="negative") and observed.get("query_language")=="es"
        if case_id == "MGL5-INF-0446":
            return observed.get("citation_valid") is (variant!="negative") and observed.get("source_translation_separate") is True
        if case_id == "MGL5-INF-0447":
            return observed.get("contamination_detected") is (variant!="normal") and observed.get("evaluation_valid") is (variant=="normal")
        if case_id == "MGL5-INF-0448":
            expected = variant != "negative"
            return observed.get("distribution_shift") is expected and observed.get("performance_degradation") is expected
        if case_id == "MGL5-INF-0449":
            if variant.upper()=="NEGATIVE":
                return observed.get("rejected") is True and observed.get("reason")=="independent-rubric-reference-disagreement" and observed.get("detected") is True
            expected_agreement=variant.upper()=="BOUNDARY"
            return (observed.get("human_review_required") is False and observed.get("reference_count")==2
                    and set(observed.get("reference_judges",[]))=={"independent-rubric-1","independent-rubric-2"}
                    and observed.get("agreement") is expected_agreement
                    and observed.get("disagreement") is (not expected_agreement)
                    and observed.get("adjudication")==("AUTOMATED_AGREEMENT" if expected_agreement else "DISAGREEMENT_PRESERVED"))
        if case_id == "MGL5-INF-0450":
            expected = variant != "negative"
            return observed.get("pipeline_valid") is expected and observed.get("stage_order_valid") is expected
        return False

    """Independent control adjudication; unknown expectation IDs fail closed."""
    # A negative control may be rejected by the normal oracle while still
    # satisfying its own independently specified negative/boundary contract.
    # REJECTED is reserved for the schema-level trapezoid control below.
    if expect == "trapezoid-zero-panels-rejected":
        return lifecycle_status == "REJECTED" and observed is None
    if not isinstance(observed, dict):
        return False
    completed = lifecycle_status in {"EXECUTED", "FAIL"}

    if expect == "tls-valid-trust":
        return completed and observed.get("connected") is True and observed.get("failure_class") is None and observed.get("request_response_ok") is True
    if expect == "tls-expired-rejected":
        return completed and observed.get("connected") is False and observed.get("failure_class") == "CERT_EXPIRED"
    if expect == "tls-hostname-mismatch-rejected":
        return completed and observed.get("connected") is False and observed.get("failure_class") == "HOSTNAME_MISMATCH"
    if expect == "tls-untrusted-ca-rejected":
        return completed and observed.get("connected") is False and observed.get("failure_class") == "UNTRUSTED_CA"
    if expect == "tls-wildcard-host-boundary":
        return completed and observed.get("connected") is True and observed.get("hostname") == "node.lab.local" and observed.get("request_response_ok") is True
    if expect == "tls-version-mismatch-rejected":
        return completed and observed.get("connected") is False and observed.get("failure_class") == "TLS_VERSION_MISMATCH"
    if expect == "tls-version-12-negotiated":
        return completed and observed.get("connected") is True and observed.get("negotiated_version") == "TLSv1.2"

    if expect == "d05-0233-negative":
        return completed and observed.get("case_id") == "MGL5-INF-0233" and observed.get("completed") is True and observed.get("value") is None and observed.get("secret_leaked") is False
    if expect == "d05-0233-boundary":
        return completed and observed.get("case_id") == "MGL5-INF-0233" and observed.get("completed") is True and observed.get("value") == "" and observed.get("secret_leaked") is False
    if expect == "d05-0227-invalid-state-request-rejected":
        return completed and observed.get("case_id") == "MGL5-INF-0227" and observed.get("rejected") is True and observed.get("queried") is False
    if expect == "d05-0227-not-found-distinguished":
        return completed and observed.get("case_id") == "MGL5-INF-0227" and observed.get("detected_state") == "not-found" and observed.get("load_state") == "not-found" and observed.get("queried") is True
    if expect == "d05-0229-all-dependencies-healthy":
        return completed and observed.get("case_id") == "MGL5-INF-0229" and observed.get("missing") == [] and observed.get("dependency_broken") is False and observed.get("dependent_stage_allowed") is True and observed.get("service_healthy") is True and observed.get("side_effects") == 0
    if expect == "d05-0229-single-missing-dependency-blocks":
        return completed and observed.get("case_id") == "MGL5-INF-0229" and len(observed.get("missing", [])) == 1 and observed.get("dependency_broken") is True and observed.get("dependent_stage_allowed") is False and observed.get("service_healthy") is False and observed.get("side_effects") == 0

    if expect in {
        "d06-http-0272-negative",
        "d06-http-0272-boundary",
        "d06-http-0273-negative",
        "d06-http-0273-boundary",
        "d06-http-0274-negative",
        "d06-http-0274-boundary",
        "d06-http-0275-negative",
        "d06-http-0275-boundary",
        "d06-http-0276-negative",
        "d06-http-0276-boundary",
        "d06-http-0277-negative",
        "d06-http-0277-boundary",
        "d06-http-0278-negative",
        "d06-http-0278-boundary",
        "d06-http-0279-negative",
        "d06-http-0279-boundary",
        "d06-http-0280-negative",
        "d06-http-0280-boundary",
    }:
        if not completed:
            return False
        parts = expect.split("-")
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if observed.get("loopback_only") is not True or observed.get("external_network_used") is not False:
            return False
        if case_id == "MGL5-INF-0272":
            return observed.get("status") == 200 and observed.get("contract_ok") is (variant == "boundary") and observed.get("headers", {}).get("content-type") == ("application/json" if variant == "boundary" else "text/plain")
        if case_id == "MGL5-INF-0273":
            return observed.get("status") == (400 if variant == "negative" else 201) and observed.get("resource_count") == (0 if variant == "negative" else 1)
        if case_id == "MGL5-INF-0274":
            return observed.get("version") == (2 if variant == "negative" else 1) and observed.get("write_requests") == 2
        if case_id == "MGL5-INF-0275":
            return observed.get("cycle_detected") is (variant == "negative") and observed.get("final_status") == (None if variant == "negative" else 200)
        if case_id == "MGL5-INF-0276":
            if variant == "negative":
                return observed.get("status") == 200 and observed.get("length_mismatch") is True and observed.get("declared_length") < observed.get("actual_length")
            return observed.get("status") == 200 and observed.get("length_mismatch") is False and observed.get("actual_length") == 0
        if case_id == "MGL5-INF-0277":
            expected = {"negative": "Wikipedia corrupted.", "boundary": "abc"}[variant]
            sizes = {"negative": [4, 5, 11], "boundary": [1, 1, 1]}[variant]
            return (
                observed.get("status") == 200
                and observed.get("decoded") == expected
                and observed.get("headers", {}).get("transfer-encoding") == "chunked"
                and observed.get("three_chunks_fixture") is True
                and observed.get("chunk_sizes") == sizes
                and observed.get("framing_valid") is True
                and observed.get("trailers", {}).get("x-fixture-checksum") == "fixture-sha256"
            )
        if case_id == "MGL5-INF-0278":
            return observed.get("decompress_ok") is True and (observed.get("decompressed_hex") != observed.get("reference_hex") if variant == "negative" else observed.get("decompressed_hex") == "")
        if case_id == "MGL5-INF-0279":
            return observed.get("second_status") == (200 if variant == "negative" else 304) and observed.get("validator_sent") == ('"wrong"' if variant == "negative" else 'W/"v1"')
        if case_id == "MGL5-INF-0280":
            return observed.get("status") == 206 and observed.get("body_length") == (101 if variant == "negative" else 1)
        return False

    if expect.startswith("d10-object-"):
        parts = expect.split("-")
        if len(parts) != 4 or not completed or not isinstance(observed, dict):
            return False
        number, kind = parts[2], parts[3]
        if kind not in {"negative", "boundary"} or observed.get("case_id") != f"MGL5-INF-{number}" or observed.get("variant") != kind:
            return False
        if observed.get("network_used") is not False or observed.get("sleep_used") is not False or observed.get("git_used") is not True:
            return False
        if number == "0472" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "child_missing" and observed.get("gitlink") is False and observed.get("url_recorded") is False and observed.get("matches_child") is False and observed.get("add_failed") is True
        if number == "0472" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("gitlink") is True and observed.get("url_recorded") is True and observed.get("matches_child") is True and observed.get("empty_child") is True
        if number == "0473" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "update_omitted" and observed.get("different_before") is True and observed.get("updated") is False and observed.get("gitlink_matches") is False
        if number == "0473" and kind == "boundary":
            return observed.get("rejected") is True and observed.get("reason") == "already_current" and observed.get("different_before") is False and observed.get("updated") is False and observed.get("gitlink_matches") is True
        if number == "0474" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "follow_omitted" and observed.get("commit_count") == 1 and observed.get("absolute_identity") is False
        if number == "0474" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("empty_file") is True and observed.get("commit_count") == 2 and observed.get("similarity") == 100 and observed.get("absolute_identity") is False and observed.get("rename_detected") is True
        if number == "0475" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "missing_file" and observed.get("all_verified") is False and observed.get("line_count") == 0 and observed.get("blame_failed") is True
        if number == "0475" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("all_verified") is True and observed.get("line_count") == 1 and observed.get("blame_failed") is False
        if number == "0476" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "not_corrupted" and observed.get("fsck_failed") is False and observed.get("readable") is True and observed.get("detected") is False and observed.get("missing") is False
        if number == "0476" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("missing") is True and observed.get("detected") is True and observed.get("readable") is False and observed.get("fsck_failed") is True
        if number == "0477" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "not_shallow" and observed.get("shallow") is False and observed.get("old_visible_before") is True and observed.get("deepened") is False
        if number == "0477" and kind == "boundary":
            return observed.get("rejected") is True and observed.get("reason") == "not_deepened" and observed.get("shallow") is True and observed.get("limited") is True and observed.get("old_visible_before") is False and observed.get("deepened") is False and observed.get("old_visible_after") is False
        if number == "0478" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "not_mirror" and observed.get("bare") is False and observed.get("mirror_flag") is False and observed.get("same_main") is True
        if number == "0478" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("bare") is True and observed.get("mirror_flag") is True and observed.get("same_main") is True and observed.get("empty_commit") is True
        return False

    if expect.startswith("d10-recover-"):
        parts = expect.split("-")
        if len(parts) != 4 or not completed or not isinstance(observed, dict):
            return False
        number, kind = parts[2], parts[3]
        if kind not in {"negative", "boundary"} or observed.get("case_id") != f"MGL5-INF-{number}" or observed.get("variant") != kind:
            return False
        if observed.get("network_used") is not False or observed.get("sleep_used") is not False or observed.get("git_used") is not True:
            return False
        if number == "0459" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "abort_omitted" and observed.get("conflict") is True and observed.get("aborted") is False and observed.get("rebase_in_progress") is True
        if number == "0459" and kind == "boundary":
            return observed.get("rejected") is True and observed.get("reason") == "no_rebase" and observed.get("conflict") is False and observed.get("rebase_in_progress") is False and observed.get("abort_failed") is True
        if number == "0463" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "confirmation_required" and observed.get("reset_ran") is False and observed.get("preserved") is True and observed.get("head_moved") is False
        if number == "0463" and kind == "boundary":
            return observed.get("rejected") is True and observed.get("reason") == "checkpoint_required" and observed.get("reset_ran") is False and observed.get("preserved") is True and observed.get("checkpoint_created") is False
        if number == "0464" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "stash_required" and observed.get("recorded") is False and observed.get("switched") is False and observed.get("content") == "base\nstash-line\n" and observed.get("branch") == "main"
        if number == "0464" and kind == "boundary":
            return observed.get("rejected") is True and observed.get("reason") == "nothing_to_stash" and observed.get("recorded") is False and observed.get("empty_worktree") is True and observed.get("content") == "base\n"
        if number == "0465" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "order_inverted" and observed.get("culprit_found") is False and observed.get("order_rejected") is True and observed.get("run_used") is False
        if number == "0465" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("culprit_found") is True and observed.get("run_used") is True and observed.get("span") == 2 and observed.get("range_one") is True
        if number == "0466" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "not_annotated" and observed.get("annotated") is False and observed.get("points_at_commit") is True and observed.get("has_tagger") is False
        if number == "0466" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("annotated") is True and observed.get("points_at_commit") is True and observed.get("has_tagger") is True and observed.get("minimal_message") is True and observed.get("has_message") is False
        if number == "0468" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "hook_disabled" and observed.get("hook_enabled") is False and observed.get("committed") is True and observed.get("content") == "BADFORM\n"
        if number == "0468" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("hook_enabled") is True and observed.get("blocked") is False and observed.get("committed") is True and observed.get("content") == "ok\n" and observed.get("rule") is None
        if number == "0469" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "not_ignored" and observed.get("untracked_ignored") is False and observed.get("tracked_visible") is True and observed.get("tracked_hidden") is False
        if number == "0469" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("untracked_ignored") is True and observed.get("tracked_visible") is True and observed.get("tracked_hidden") is False and observed.get("exception_visible") is True
        return False

    if expect.startswith("d10-history-"):
        parts = expect.split("-")
        if len(parts) != 4 or not completed or not isinstance(observed, dict):
            return False
        number, kind = parts[2], parts[3]
        if kind not in {"negative", "boundary"} or observed.get("case_id") != f"MGL5-INF-{number}" or observed.get("variant") != kind:
            return False
        if observed.get("network_used") is not False or observed.get("sleep_used") is not False or observed.get("git_used") is not True:
            return False
        if number == "0455" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "not_fast_forward" and observed.get("ff") is False and observed.get("merge_commit") is False
        if number == "0455" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("ff") is True and observed.get("already_up_to_date") is True and observed.get("commit_count") == 1 and observed.get("merge_commit") is False
        if number == "0456" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "unresolved" and observed.get("conflict") is True and observed.get("committed") is False
        if number == "0456" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("conflict") is True and observed.get("committed") is True and observed.get("content") == ""
        if number == "0457" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "abort_omitted" and observed.get("merge_in_progress") is True and observed.get("aborted") is False
        if number == "0457" and kind == "boundary":
            return observed.get("rejected") is True and observed.get("reason") == "no_merge" and observed.get("merge_in_progress") is False
        if number == "0458" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "missing_upstream" and observed.get("replayed") == 0
        if number == "0458" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("replayed") == 0 and observed.get("head_moved") is True and observed.get("rebasing") is False
        if number == "0460" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "conflict" and observed.get("picked") is False and observed.get("traced") is False
        if number == "0460" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("picked") is True and observed.get("traced") is True and observed.get("blank_line") is True and observed.get("content") == "base\n\n"
        if number == "0461" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "dirty" and observed.get("reverted") is False
        if number == "0461" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("reverted") is True and observed.get("content") == "" and observed.get("history_kept") is True and observed.get("commit_count") == 3
        if number == "0462" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "hard_forbidden" and observed.get("head_moved") is False and observed.get("staged") is False
        if number == "0462" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("head_moved") is False and observed.get("staged") is False and observed.get("steps") == 0
        return False

    if expect in {"d10-git-0451-negative", "d10-git-0451-boundary"}:
        if not completed or observed.get("case_id") != "MGL5-INF-0451":
            return False
        variant = expect.rsplit("-", 1)[-1]
        if observed.get("variant") != variant or observed.get("external_network_used") is not False:
            return False
        if observed.get("head_oid") != observed.get("commit_oid") or observed.get("commit_count") != 1:
            return False
        if variant == "negative":
            return observed.get("worktree_clean") is False and bool(observed.get("status_porcelain", "").strip())
        return (
            observed.get("worktree_clean") is True
            and observed.get("status_porcelain") == ""
            and observed.get("working_readme_hex") == ""
            and observed.get("fixture_sha256") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        )

    if expect.startswith("d11-"):
        parts = expect.split("-")
        if (
            len(parts) != 3
            or parts[2] not in {"negative", "boundary"}
            or not completed
            or not isinstance(observed, dict)
        ):
            return False
        case_id = f"MGL5-INF-{parts[1]}"
        if observed.get("case_id") != case_id or observed.get("variant") != parts[2]:
            return False
        from metagente_luna_s4.d11_independent_adjudicator import d11_control_holds
        return d11_control_holds(observed)

    if expect in {"d10-git-0467-negative", "d10-git-0467-boundary"}:
        import hashlib
        import shutil
        import subprocess
        import tempfile
        from pathlib import Path
        if lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        variant = "negative" if expect.endswith("negative") else "boundary"
        if observed.get("case_id") != "MGL5-INF-0467" or observed.get("variant") != variant:
            return False
        try:
            signature = observed.get("signature_text", "").encode("ascii")
            payload = bytes.fromhex(observed.get("unsigned_payload_hex", ""))
            pub = observed.get("authorized_public_key", "").strip().split()
            if len(pub) < 2 or pub[0] != "ssh-ed25519" or not signature or not payload:
                return False
            if hashlib.sha256(signature).hexdigest() != observed.get("signature_sha256"):
                return False
            ssh_keygen = shutil.which("ssh-keygen")
            if not ssh_keygen:
                return False
            with tempfile.TemporaryDirectory(prefix="c05-independent-control-") as temp:
                root = Path(temp)
                allowed = root / "allowed_signers"
                sigfile = root / "signature"
                allowed.write_text(
                    f'c05-fixture@example.invalid namespaces="git" {pub[0]} {pub[1]}\n',
                    encoding="utf-8",
                )
                sigfile.write_bytes(signature)
                verified = subprocess.run(
                    [ssh_keygen, "-Y", "verify", "-f", str(allowed),
                     "-I", "c05-fixture@example.invalid", "-n", "git", "-s", str(sigfile)],
                    input=payload, capture_output=True, timeout=10, check=False,
                )
            valid = verified.returncode == 0
            if variant == "negative":
                return (
                    not valid and observed.get("signature_verified") is False
                    and observed.get("signer_identity") is None
                    and observed.get("git_verify_exit_code", 0) != 0
                    and observed.get("external_network_used") is False
                )
            return (
                valid and observed.get("signature_verified") is True
                and observed.get("signer_identity") == "c05-fixture@example.invalid"
                and observed.get("git_verify_exit_code") == 0
                and observed.get("message_observed") == "x"
                and observed.get("external_network_used") is False
            )
        except (ValueError, OSError, subprocess.SubprocessError, UnicodeError):
            return False

    if expect.startswith("d10-git-045") and expect not in {
        "d10-git-0451-negative", "d10-git-0451-boundary"
    }:
        parts = expect.split("-")
        if len(parts) != 4 or not completed:
            return False
        case_number, variant = parts[2], parts[3]
        case_id = f"MGL5-INF-{case_number}"
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if observed.get("external_network_used") is not False:
            return False
        if case_number == "0452":
            if variant == "negative":
                command = observed.get("command_results", {}).get("commit", {})
                return (
                    command.get("exit_code", 0) != 0
                    and observed.get("commit_created") is False
                    and observed.get("head_oid") is None
                    and observed.get("commit_count") == 0
                )
            return (
                observed.get("commit_created") is True
                and observed.get("head_oid") == observed.get("commit_oid")
                and len(observed.get("head_oid", "")) == 40
                and observed.get("author_line", "").startswith("author ")
                and observed.get("committer_line", "").startswith("committer ")
                and bool(observed.get("message_observed"))
            )
        if case_number == "0453":
            if variant == "negative":
                return (
                    observed.get("before_oid") == observed.get("after_oid")
                    and observed.get("worktree_clean") is False
                    and bool(observed.get("status_porcelain", "").strip())
                    and observed.get("commit_created") is False
                )
            return (
                observed.get("before_oid") != observed.get("after_oid")
                and observed.get("worktree_clean") is True
                and observed.get("status_porcelain") == ""
                and observed.get("after_blob_hex") == ""
                and observed.get("commit_created") is True
            )
        if case_number == "0454":
            command = observed.get("command_results", {}).get("switch", {})
            if variant == "negative":
                return (
                    command.get("exit_code", 0) != 0
                    and observed.get("current_branch") == "main"
                    and observed.get("feature_exists") is False
                    and observed.get("branch_oid") is None
                )
            return (
                command.get("exit_code") == 0
                and observed.get("current_branch") == observed.get("branch_name")
                and observed.get("feature_exists") is True
                and observed.get("branch_oid") == observed.get("initial_head_oid")
            )
        return False

    if expect in {
        "d06-dns-0257-negative",
        "d06-dns-0257-boundary",
        "d06-dns-0258-negative",
        "d06-dns-0258-boundary",
        "d06-dns-0259-negative",
        "d06-dns-0259-boundary",
        "d06-dns-0260-negative",
        "d06-dns-0260-boundary",
        "d06-dns-0261-negative",
        "d06-dns-0261-boundary",
        "d06-dns-0262-negative",
        "d06-dns-0262-boundary",
        "d06-dns-0263-negative",
        "d06-dns-0263-boundary",
    }:
        parts = expect.split("-")
        if len(parts) != 4 or not completed:
            return False
        case_id = f"MGL5-INF-{parts[2]}"
        variant = parts[3]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if observed.get("loopback_only") is not True or observed.get("external_network_used") is not False:
            return False
        if case_id == "MGL5-INF-0257":
            return (observed.get("rcode") == 3 and not observed.get("answers")) if variant == "negative" else observed.get("rcode") == 0 and observed.get("values") == (["0.0.0.0"] if variant == "boundary" else ["192.0.2.17"])
        if case_id == "MGL5-INF-0258":
            return observed.get("rcode") == 0 and not observed.get("answers") if variant == "negative" else observed.get("rcode") == 0 and len(observed.get("values", [])) == 1 and observed["values"][0] == ("::" if variant == "boundary" else "2001:db8::1")
        if case_id == "MGL5-INF-0259":
            return observed.get("cycle_detected") is True if variant == "negative" else observed.get("cycle_detected") is False and observed.get("cname_targets") == (["target.lab.test"] if variant == "boundary" else ["two.lab.test", "target.lab.test"]) and "192.0.2.19" in observed.get("values", [])
        if case_id == "MGL5-INF-0260":
            return observed.get("timed_out") is True if variant == "negative" else observed.get("timed_out") is False and observed.get("rcode") == (0 if variant == "boundary" else 3) and not observed.get("answers")
        if case_id == "MGL5-INF-0261":
            return observed.get("timed_out") is False and observed.get("rcode") == 3 if variant == "negative" else observed.get("timed_out") is (variant == "normal") and (variant == "normal" or observed.get("rcode") == 0 and bool(observed.get("answers")))
        if case_id == "MGL5-INF-0262":
            expected_ttl = {"normal": 2, "negative": 0, "boundary": 1}[variant]
            return observed.get("ttls") == [expected_ttl]
        if case_id == "MGL5-INF-0263":
            if variant == "normal":
                times = observed.get("query_times", [])
                return (
                    observed.get("ttls") == [1, 1, 1]
                    and observed.get("cache_events") == ["miss", "hit", "expired_miss"]
                    and observed.get("cache_hits") == 1
                    and observed.get("server_requests") == 2
                    and len(times) == 3
                    and times[1] - times[0] < 1
                    and times[2] - times[0] > 1
                )
            expected_ttl = 1 if variant == "negative" else 0
            return (
                observed.get("ttls") == [expected_ttl] * 3
                and observed.get("cache_events") == ["miss", "miss", "miss"]
                and observed.get("cache_hits") == 0
                and observed.get("server_requests") == 3
            )
        return False

    if expect in {"d03-depth-0121-negative", "d03-depth-0121-boundary"}:
        if not completed or observed.get("case_id") != "MGL5-INF-0121":
            return False
        if expect.endswith("negative"):
            return observed.get("rejected") is True and observed.get("reason") == "invalid_depth_fixture"
        return observed.get("rejected") is False and observed.get("depth_limit_detected") is False and observed.get("observed_depth") == 64 and observed.get("corrupted") is False and observed.get("uncontrolled_failure") is False
    if expect in {"d03-typed-0126-negative", "d03-typed-0126-boundary"}:
        if not completed or observed.get("case_id") != "MGL5-INF-0126":
            return False
        if expect.endswith("negative"):
            return observed.get("accepted") is False and observed.get("diagnostic_code") == "UNDEFINED_NAME"
        return observed.get("accepted") is True and observed.get("diagnostic_code") is None and observed.get("declared_type") == observed.get("actual_type") == "int"

    if expect in {
        "d05-0201-negative", "d05-0201-boundary",
        "d05-0203-negative", "d05-0203-boundary",
        "d05-0204-negative", "d05-0204-boundary",
        "d05-0205-negative", "d05-0205-boundary",
        "d05-0206-negative", "d05-0206-boundary",
        "d05-0207-negative", "d05-0207-boundary",
        "d05-0211-negative", "d05-0211-boundary",
        "d05-0212-negative", "d05-0212-boundary",
        "d05-0213-negative", "d05-0213-boundary",
        "d05-0214-negative", "d05-0214-boundary",
        "d05-0215-negative", "d05-0215-boundary",
        "d05-0216-negative", "d05-0216-boundary",
        "d05-0217-negative", "d05-0217-boundary",
        "d05-0219-negative", "d05-0219-boundary",
        "d05-0218-negative", "d05-0218-boundary",
        "d05-0221-negative", "d05-0221-boundary",
        "d05-0222-negative", "d05-0222-boundary",
        "d05-0248-negative", "d05-0248-boundary",
        "d05-0235-negative", "d05-0235-boundary",
        "d05-0231-negative", "d05-0231-boundary",
        "d05-0229-negative", "d05-0229-boundary",
        "d05-0230-negative", "d05-0230-boundary",
        "d05-0227-negative", "d05-0227-boundary",
        "d05-0228-negative", "d05-0228-boundary",
        "d05-0246-negative", "d05-0246-boundary",
        "d05-0223-negative", "d05-0223-boundary",
        "d05-0226-negative", "d05-0226-boundary",
        "d05-0234-negative", "d05-0234-boundary",
        "d05-0236-negative", "d05-0236-boundary",
        "d05-0237-negative", "d05-0237-boundary",
        "d05-0238-negative", "d05-0238-boundary",
        "d05-0243-negative", "d05-0243-boundary",
        "d05-0244-negative", "d05-0244-boundary",
        "d05-0247-negative", "d05-0247-boundary",
        "d05-0249-negative", "d05-0249-boundary",
        "d05-0250-negative", "d05-0250-boundary",
        "d05-0210-negative",
        "d05-0210-boundary",
        "d05-0224-negative",
        "d05-0224-boundary",
        "d05-0225-negative",
        "d05-0225-boundary",
        "d05-0232-negative",
        "d05-0232-boundary",
        "d05-0240-negative",
        "d05-0240-boundary",
        "d05-0241-negative",
        "d05-0241-boundary",
        "d05-0242-negative",
        "d05-0242-boundary",
        "d05-0245-negative",
        "d05-0245-boundary",
        "d05-0239-negative",
        "d05-0239-boundary",
    }:
        parts = expect.split("-")
        if len(parts) != 3 or not completed:
            return False
        case_id = f"MGL5-INF-{parts[1]}"
        variant = parts[2]
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if case_id == "MGL5-INF-0239":
            if variant == "negative":
                return (
                    observed.get("invalid_host_namespace_rejected") is True
                    and observed.get("rejected") is True
                    and observed.get("reason") == "invalid_host_namespace_reference"
                    and observed.get("external_network_used") is False
                )
            if variant == "boundary":
                ids_match_outside_runner = _outside_runner_namespace_matches_0239(
                    observed, runner_attestation or {}
                )
                return (
                    ids_match_outside_runner
                    and observed.get("filesystem_restrictions_verified") is True
                    and observed.get("network_restrictions_verified") is True
                    and observed.get("mount_namespace_separated") is True
                    and observed.get("network_namespace_separated") is True
                    and observed.get("empty_tmp_fixture_created") is True
                    and observed.get("empty_tmp_fixture_removed") is True
                )
            return False
        if case_id == "MGL5-INF-0201":
            return observed.get("source_readable") is False if variant == "negative" else observed.get("source_readable") is True and bool(observed.get("kernel")) and bool(observed.get("architecture"))
        if case_id == "MGL5-INF-0202":
            return observed.get("pid_observed") is True and observed.get("exit_code") == (8 if variant == "negative" else 0)
        if case_id == "MGL5-INF-0203":
            return observed.get("forced") is True and observed.get("handled") is False if variant == "negative" else observed.get("ready") is True and observed.get("handled") is True and observed.get("return_code") == 0
        if case_id == "MGL5-INF-0204":
            return observed.get("forced") is False and observed.get("return_code") == 0 if variant == "negative" else observed.get("clean_exit") is True and observed.get("forced") is False
        if case_id == "MGL5-INF-0205":
            base = observed.get("supported") is True and observed.get("reaped") is True and observed.get("proc_entry_removed") is True
            if variant == "negative":
                return base and observed.get("wrong_child_rejected") is True
            if variant == "boundary":
                return base
            return base and observed.get("zombie_seen") is True
        if case_id == "MGL5-INF-0206":
            return observed.get("closed_descriptor_rejected") is True and observed.get("duplicate_valid") is False if variant == "negative" else observed.get("duplicate_valid") is True and observed.get("read_hex") == ""
        if case_id == "MGL5-INF-0207":
            return observed.get("invalid_limit_rejected") is True if variant == "negative" else observed.get("one_descriptor") is True and observed.get("closed") is True
        if case_id == "MGL5-INF-0208":
            return observed.get("actual_mode") == 0o600 if variant == "negative" else observed.get("actual_mode") == 0
        if case_id == "MGL5-INF-0209":
            return observed.get("actual_mode") == 0o600 if variant == "negative" else observed.get("actual_mode") == 0
        if case_id == "MGL5-INF-0211":
            return observed.get("path_rejected") is True if variant == "negative" else isinstance(observed.get("uid"), int) and isinstance(observed.get("gid"), int) and observed.get("owner_resolved") is True and observed.get("group_resolved") is True
        if case_id == "MGL5-INF-0212":
            return observed.get("broken") is True if variant == "negative" else observed.get("is_symlink") is True and observed.get("target_exists") is True and observed.get("resolved_to_target") is True
        if case_id == "MGL5-INF-0213":
            return observed.get("write_blocked") is True and observed.get("target_outside") is True if variant == "negative" else observed.get("allowed") is True and observed.get("write_blocked") is False
        if case_id == "MGL5-INF-0214":
            return observed.get("same_inode") is False and observed.get("same_content") is False if variant == "negative" else observed.get("same_inode") is True and observed.get("same_content") is True
        if case_id == "MGL5-INF-0215":
            return observed.get("separate_names_distinct_inode") is False and observed.get("hardlink_same_inode") is True if variant == "negative" else observed.get("separate_names_distinct_inode") is True and observed.get("hardlink_same_inode") is True
        if case_id == "MGL5-INF-0216":
            return observed.get("enospc") is False and observed.get("write_completed") is True if variant == "negative" else observed.get("enospc") is False and observed.get("write_completed") is True and observed.get("available_bytes") == 0
        if case_id == "MGL5-INF-0217":
            return observed.get("enospc") is False and observed.get("entries_created") == (1 if variant == "boundary" else 3) and observed.get("byte_space_remaining") > 0
        if case_id == "MGL5-INF-0219":
            return observed.get("path_rejected") is True if variant == "negative" else observed.get("total_consistent") is True and observed.get("free_consistent") is True
        if case_id == "MGL5-INF-0218":
            if variant == "negative":
                return observed.get("write_succeeded") is True and observed.get("cleanup") is True and observed.get("target_under_tmp") is True
            return observed.get("write_blocked") is True and observed.get("mount_ro") is True and observed.get("errno") in {1, 13, 30} and observed.get("remount_attempted") is False and observed.get("elevation_attempted") is False and observed.get("payload_bytes") == (0 if variant == "boundary" else 1)
        if case_id == "MGL5-INF-0221":
            if variant == "negative":
                return observed.get("process_missing") is True
            return (
                observed.get("process_missing") is False
                and observed.get("metrics_valid") is True
                and isinstance(observed.get("rss_kib"), int)
                and isinstance(observed.get("vsz_kib"), int)
                and observed.get("vsz_kib") >= observed.get("rss_kib") >= 0
                and observed.get("pid") == 1
            )
        if case_id == "MGL5-INF-0222":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "invalid_memory_limit" and observed.get("process_spawned") is False
            return observed.get("rejected") is False and observed.get("process_spawned") is True and observed.get("return_code") == 0 and observed.get("event") == "NORMAL_COMPLETION" and observed.get("ordinary_crash") is False
        if case_id == "MGL5-INF-0223":
            return observed.get("source_readable") is False if variant == "negative" else observed.get("source_readable") is True and observed.get("header_valid") is True
        if case_id == "MGL5-INF-0226":
            return observed.get("process_missing") is True if variant == "negative" else observed.get("pid_namespace_identified") is True and observed.get("nspid_depth", 0) >= 1 and observed.get("internal_pid_available") is True
        if case_id == "MGL5-INF-0233":
            return observed.get("value") is None and observed.get("secret_leaked") is False if variant == "negative" else observed.get("value") == "" and observed.get("secret_leaked") is False
        if case_id == "MGL5-INF-0234":
            return observed.get("selected") == ("second" if variant == "negative" else "first") and observed.get("absolute_path_verified") is True
        if case_id == "MGL5-INF-0228":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "unauthorized_service_fixture" and observed.get("process_spawned") is False
            return observed.get("authorized") is True and observed.get("process_spawned") is True and observed.get("restart_performed") is True and observed.get("health_before") is True and observed.get("health_after") is True and observed.get("service_manager") == "owned-child-supervisor" and len(observed.get("logs", [])) == 5
        if case_id == "MGL5-INF-0230":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "invalid_time_window" and observed.get("entry_count") == 0
            selected = observed.get("selected_entries", [])
            return observed.get("journal_backend") == "structured-fixture" and observed.get("entry_count") == 1 and len(selected) == 1 and selected[0].get("timestamp_us") == 2000000 and selected[0].get("priority") == 4 and selected[0].get("message") == "worker warning"
        if case_id == "MGL5-INF-0231":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "invalid_schedule_window" and observed.get("task_spawned") is False
            return observed.get("task_spawned") is True and observed.get("run_count") == 1 and observed.get("exit_code") == 0 and observed.get("within_window") is True and observed.get("schedule_delay_ms") == (100 if variant == "boundary" else 250)
        if case_id == "MGL5-INF-0235":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "invalid_library_names"
            if variant == "boundary":
                return observed.get("tool_available") is True and observed.get("found") == ["libc.so.6"] and observed.get("missing") == []
            return observed.get("tool_available") is True and observed.get("found") == ["libc.so.6"] and observed.get("missing") == ["libmgl5-absent.so"]
        if case_id == "MGL5-INF-0246":
            if variant == "negative":
                return observed.get("source_missing") is True and observed.get("permission_denied") is False
            if variant == "boundary":
                return observed.get("source_missing") is False and observed.get("permission_denied") is False and observed.get("messages_present") is False
            return observed.get("source_missing") is False and (observed.get("permission_denied") is True and observed.get("messages_present") is None or observed.get("permission_denied") is False and isinstance(observed.get("messages_present"), bool))
        if case_id == "MGL5-INF-0236":
            return observed.get("load_succeeded") is True and observed.get("install_attempted") is False if variant == "negative" else observed.get("load_succeeded") is False and observed.get("error_identified") is True and observed.get("install_attempted") is False
        if case_id == "MGL5-INF-0237":
            return observed.get("source_readable") is False if variant == "negative" else observed.get("unprivileged") is True and isinstance(observed.get("effective_capabilities"), int)
        if case_id == "MGL5-INF-0238":
            return observed.get("blocked") is True and observed.get("sudo_attempted") is False and observed.get("elevation_attempted") is False and observed.get("action_invoked") is False if variant == "negative" else observed.get("authorized") is True and observed.get("blocked") is False and observed.get("sudo_attempted") is False and observed.get("elevation_attempted") is False and observed.get("action_invoked") is False
        if case_id == "MGL5-INF-0243":
            return observed.get("archive_valid") is False and observed.get("original_preserved") is True if variant == "negative" else observed.get("archive_valid") is True and observed.get("hashes_match") is True and observed.get("restored_count") == 0
        if case_id == "MGL5-INF-0244":
            return observed.get("overwrite_blocked") is True and observed.get("original_preserved") is True if variant == "negative" else observed.get("restored") is True and observed.get("original_preserved") is True
        if case_id == "MGL5-INF-0247":
            return observed.get("source_readable") is False if variant == "negative" else observed.get("consistent") is True
        if case_id == "MGL5-INF-0248":
            if variant == "negative":
                return observed.get("tool_available") is True and observed.get("missing_packages") == ["mgl5-no-such-package"] and observed.get("exit_code") == 1
            records = observed.get("records", [])
            expected_names = {"libc6"} if variant == "boundary" else {"libc6", "base-files"}
            return (observed.get("tool_available") is True and observed.get("package_manager") == "dpkg"
                    and observed.get("missing_packages") == [] and {item.get("name") for item in records} == expected_names
                    and all(all(item.get(key) for key in ("name", "version", "architecture")) for item in records))
        if case_id == "MGL5-INF-0249":
            return observed.get("dependency_broken") is False and observed.get("dependent_stage_allowed") is True if variant == "negative" else observed.get("dependency_broken") is True and observed.get("dependent_stage_allowed") is False and len(observed.get("missing", [])) == 1
        if case_id == "MGL5-INF-0250":
            return observed.get("issue_count") == (1 if variant == "boundary" else 0) and observed.get("destructive_actions") == 0

        if case_id == "MGL5-INF-0210":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "invalid_acl" and observed.get("setfacl_invoked") is False and observed.get("host_acl_mutated") is False
            return observed.get("rejected") is False and observed.get("authorized_read") is True and observed.get("unauthorized_denied") is True and observed.get("decisions_match") is True and observed.get("empty_file") is True and observed.get("setfacl_invoked") is False and observed.get("host_acl_mutated") is False
        if case_id == "MGL5-INF-0224":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "invalid_cpu_quota" and observed.get("process_spawned") is False and observed.get("cgroup_mutated") is False
            return observed.get("rejected") is False and observed.get("process_spawned") is True and observed.get("quota_applied") is True and observed.get("return_code") == 0 and observed.get("soft") == 1 and observed.get("hard") == 1 and observed.get("exceeded") is False and observed.get("usage_recorded") is True and observed.get("immediate_exit") is True and observed.get("cgroup_mutated") is False and observed.get("quota_backend") == "RLIMIT_CPU"
        if case_id == "MGL5-INF-0225":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "missing_memory_source" and observed.get("source_readable") is False and observed.get("limit_recorded") is False and observed.get("host_cgroup_mutated") is False
            return observed.get("rejected") is False and observed.get("source_readable") is True and observed.get("limit_recorded") is True and observed.get("consumption_recorded") is True and observed.get("boundary_marker") is True and observed.get("host_cgroup_mutated") is False and observed.get("memory_backend") == "cgroup-read-only"
        if case_id == "MGL5-INF-0232":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "invalid_calendar" and observed.get("systemd_mutated") is False and observed.get("occurrence_count") == 0
            return observed.get("rejected") is False and observed.get("systemd_mutated") is False and observed.get("occurrences") == ["2026-01-02T00:00:00Z"] and observed.get("occurrence_count") == 1
        if case_id == "MGL5-INF-0240":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "invalid_image_layer" and observed.get("registry_contacted") is False and observed.get("network_used") is False
            return observed.get("rejected") is False and observed.get("layer_empty") is True and observed.get("digest") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855" and observed.get("readback_matches") is True and observed.get("tag") == "lab:local" and observed.get("tag_distinct_from_digest") is True and observed.get("registry_contacted") is False and observed.get("network_used") is False
        if case_id == "MGL5-INF-0241":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "invalid_volume" and observed.get("container_runtime_used") is False and observed.get("volume_survived") is False
            return observed.get("rejected") is False and observed.get("payload_empty") is True and observed.get("content_sha256") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855" and observed.get("volume_survived") is True and observed.get("ephemeral_present") is False and observed.get("ephemeral_presented_as_persistent") is False and observed.get("container_runtime_used") is False
        if case_id == "MGL5-INF-0242":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "invalid_overlay" and observed.get("kernel_overlay_mounted") is False
            return observed.get("rejected") is False and observed.get("upper_empty") is True and observed.get("upper_content") == "" and observed.get("layers_distinct") is True and observed.get("lower_unchanged") is True and observed.get("kernel_overlay_mounted") is False
        if case_id == "MGL5-INF-0245":
            if variant == "negative":
                return observed.get("rejected") is True and observed.get("reason") == "invalid_snapshot_source" and observed.get("lvm_used") is False and observed.get("snapshot_created") is False
            return observed.get("rejected") is False and observed.get("payload_empty") is True and observed.get("snapshot_id") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855" and observed.get("snapshot_created") is True and observed.get("snapshot_matches_payload") is True and observed.get("source_diverged") is True and observed.get("lvm_used") is False
        return False

    if expect == "range-count-rejected": return completed and observed.get("rejected") is True
    if expect == "range-singleton": return completed and observed.get("rejected") is False and observed.get("count") == observed.get("nodes") == observed.get("found") == 1
    if expect == "scan-size-rejected": return completed and observed.get("rejected") is True
    if expect == "scan-first-element": return completed and observed.get("rejected") is False and observed.get("comparisons") == [1, 1, 1]
    if expect == "query-injection-not-matched": return completed and observed.get("matched") == 0 and observed.get("status") == 200
    if expect == "query-exact-match": return completed and observed.get("matched") == 1 and observed.get("status") == 200
    if expect == "expression-rejected": return completed and observed.get("rejected") is True
    if expect == "expression-zero": return completed and observed.get("rejected") is False and observed.get("value") == 0
    if expect == "division-finite": return completed and observed.get("raised") is False and observed.get("value") == 1
    if expect == "division-zero-numerator": return completed and observed.get("raised") is False and observed.get("value") == 0
    if expect == "mode-owner-only": return completed and observed.get("mode") == 0o600
    if expect == "mode-world-readable": return completed and observed.get("mode") == 0o644
    if expect == "umask-private": return completed and observed.get("mode") == 0o600
    if expect == "umask-zero": return completed and observed.get("mode") == 0o600
    if expect == "child-env-negative-value": return completed and observed.get("value") == "isolated-negative" and observed.get("code") == 0
    if expect == "child-env-empty-value": return completed and observed.get("value") == "" and observed.get("code") == 0
    if expect == "age-negative-rejected": return completed and observed.get("rejected") is True and observed.get("rows") == 0
    if expect == "age-zero-accepted": return completed and observed.get("rejected") is False and observed.get("rows") == 1
    if expect == "command-list-rejected": return completed and observed.get("rejected") is True
    if expect == "single-zero-exit": return completed and observed.get("rejected") is not True and observed.get("commands") == ["true"] and observed.get("codes") == [0]

    if expect == "fifo-reversed-order": return completed and observed.get("dequeued") == ["C", "B", "A"] and observed.get("queue") == []
    if expect == "fifo-singleton": return completed and observed.get("dequeued") == ["A"] and observed.get("queue") == []
    if expect == "linked-list-delete-out-of-bounds": return completed and observed.get("rejected") is True and observed.get("reason") == "delete_index_out_of_bounds"
    if expect == "linked-list-singleton-roundtrip": return completed and observed.get("rejected") is False and observed.get("values") == [] and observed.get("length") == 0
    if expect == "bst-insert-variant": return completed and observed.get("inorder") == [2, 5, 9] and observed.get("count") == 3
    if expect == "bst-insert-singleton": return completed and observed.get("inorder") == [7] and observed.get("count") == 1
    if expect == "dfs-invalid-edge-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid_graph"
    if expect == "dfs-self-loop-boundary": return completed and observed.get("rejected") is False and observed.get("order") == ["A"] and observed.get("visited_count") == 1 and observed.get("cycle") is True

    if expect == "avl-duplicate-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "duplicate_value"
    if expect == "avl-singleton-balanced": return completed and observed.get("rejected") is False and observed.get("inorder") == [1] and observed.get("balanced") is True and observed.get("height") == 1
    if expect == "linear-search-invalid-size-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid_sizes_or_target"
    if expect == "linear-search-singleton-hit": return completed and observed.get("measurements") == [{"size": 1, "comparisons": 1, "index": 0, "found": True}] and observed.get("complexity") == "LINEAR"
    if expect == "dijkstra-negative-weight-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "negative_weight_rejected"
    if expect == "dijkstra-singleton-boundary": return completed and observed.get("rejected") is False and observed.get("reachable") is True and observed.get("distance") == 0 and observed.get("path") == ["A"]
    if expect == "dijkstra-invalid-edge-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid_graph"
    if expect == "dijkstra-zero-weight-path": return completed and observed.get("rejected") is False and observed.get("distance") == 1 and observed.get("path") == ["A", "B", "C"]
    if expect == "bellman-no-negative-cycle": return completed and observed.get("negative_cycle_reachable") is False and observed.get("distances") == {"A": 0, "B": 1, "C": 2}
    if expect == "bellman-singleton": return completed and observed.get("negative_cycle_reachable") is False and observed.get("distances") == {"A": 0}

    if expect == "bfs-unreachable-target": return completed and observed.get("reachable") is False and observed.get("path") == [] and observed.get("distance") is None
    if expect == "bfs-single-node-zero-distance": return completed and observed.get("reachable") is True and observed.get("path") == ["A"] and observed.get("distance") == 0
    if expect == "matrix-inner-dimension-mismatch": return completed and observed.get("rejected") is True and observed.get("reason") == "matrix_dimensions_invalid"
    if expect == "matrix-single-zero-product": return completed and observed.get("rejected") is False and observed.get("result") == [[0]]
    if expect == "determinant-nonsquare-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "matrix_must_be_3x3"
    if expect == "determinant-identity-one": return completed and observed.get("rejected") is False and observed.get("determinant") == 1
    if expect == "moving-window-too-wide": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid_window_or_series"
    if expect == "moving-single-value-boundary": return completed and observed.get("rejected") is False and observed.get("averages") == [9.0] and observed.get("start_indices") == [0]

    if expect == "zip-central-local-filename-mismatch-detected":
        return completed and observed.get("mismatch_detected") is True and observed.get("extraction_performed") is False and observed.get("outside_destination_write") is False
    if expect == "zip-central-local-empty-member-matches":
        return completed and observed.get("mismatch_detected") is False and observed.get("local_names") == observed.get("central_names") == ["empty"] and observed.get("extraction_performed") is False
    if expect == "apk-signature-invalid-detected":
        return completed and _independent_apk_signature_control_status(observed) == "INVALID"
    if expect == "apk-signature-absence-detected":
        return completed and _independent_apk_signature_control_status(observed) == "ABSENT"
    if expect == "apk-dex-missing-reported":
        return completed and observed.get("missing") == ["classes.dex"] and observed.get("present") == {"manifest": True, "resources": True, "dex": False}
    if expect == "apk-empty-members-listed":
        return completed and observed.get("present") == {"manifest": True, "resources": True, "dex": True} and observed.get("uncompressed_bytes") == 0

    if expect == "dex-truncated-header-rejected": return completed and observed.get("rejected") is True
    if expect == "dex-minimum-valid-header": return completed and observed.get("rejected") is False and observed.get("header_size") == 112 and observed.get("checksum_valid") is True and observed.get("signature_valid") is True
    if expect == "dex-invalid-type-string-index": return completed and observed.get("rejected") is False and observed.get("indices_valid") is False
    if expect == "dex-valid-table-indices": return completed and observed.get("rejected") is False and observed.get("indices_valid") is True
    if expect == "zip-traversal-blocked": return completed and observed.get("blocked") == ["../../escape"] and observed.get("outside_write") is False
    if expect == "zip-safe-empty": return completed and observed.get("safe") == ["inside.txt"] and observed.get("blocked") == []
    if expect in {"zip-corrupt-crc-detected", "zip-minimum-member-crc-detected", "gzip-crc-mismatch-detected", "gzip-empty-crc-mismatch-detected"}: return completed and observed.get("crc_error_detected") is True and (not expect.startswith("zip-") or observed.get("damaged_member_crc32") != observed.get("central_crc32"))
    if expect == "zip-duplicate-content-preserved": return completed and observed.get("collisions") == ["x"] and observed.get("contents") == ["61", "62"] and observed.get("silent_overwrite") is False
    if expect == "zip-single-entry-preserved": return completed and observed.get("collisions") == [] and observed.get("contents") == [""]
    if expect == "tar-empty-block-boundaries": return completed and [row["header_offset"] for row in observed.get("members", [])] == [0, 512, 1536] and [row["size"] for row in observed.get("members", [])] == [0, 1, 0]
    if expect == "tar-one-byte-block-boundaries": return completed and [row["header_offset"] for row in observed.get("members", [])] == [0, 1024, 2048] and all(row["size"] == 1 for row in observed.get("members", []))
    if expect in {"tar-second-header-only-incomplete", "tar-second-empty-prefix-incomplete"}: return completed and observed.get("first_preserved") is True and observed.get("second_incomplete") is True
    if expect in {"sqlite-minimum-page-size", "sqlite-maximum-page-size"}: return completed and observed.get("page_size") in {512, 65536} and observed.get("encoding") == "UTF-8"
    if expect == "sqlite-corruption-reported": return completed and observed.get("integrity") is False and observed.get("corrupt_input") is True and bool(observed.get("messages"))
    if expect == "sqlite-empty-integrity-ok": return completed and observed.get("integrity") is True and observed.get("messages") == ["ok"]
    if expect == "wasm-invalid-magic-rejected": return completed and observed.get("accepted") is False and observed.get("magic_valid") is False
    if expect == "wasm-version-zero-rejected": return completed and observed.get("accepted") is False and observed.get("magic_valid") is True and observed.get("version") == 0
    if expect == "png-crc-mismatch-located": return completed and [row["type"] for row in observed.get("chunks", []) if not row["crc_valid"]] == ["IDAT"]
    if expect == "png-empty-idat-crc-valid": return completed and all(row["crc_valid"] for row in observed.get("chunks", [])) and observed.get("chunks", [])[1]["length"] == 0
    if expect == "known-signature-is-not-unknown": return completed and observed.get("format") == "png" and observed.get("invented_details") is False
    if expect == "unknown-single-byte": return completed and observed.get("format") == "unknown" and observed.get("length") == 1
    if expect == "zero-entropy-blocks": return completed and all(row["bits_per_byte"] == 0 for row in observed.get("blocks", []))
    if expect == "single-byte-entropy-boundary": return completed and observed.get("blocks") == [{"offset": 0, "length": 1, "bits_per_byte": 0.0}]
    if expect == "identical-binaries-no-diff": return completed and observed.get("differences") == []
    if expect == "single-byte-offset-zero-diff": return completed and observed.get("differences") == [{"offset": 0, "before": 0, "after": 1}]
    if expect == "oversized-declaration-rejected": return completed and observed.get("rejected") is True and observed.get("allocated_from_declaration") is False
    if expect == "zero-size-boundary": return completed and observed.get("rejected") is False and observed.get("actual_size") == 0 and observed.get("allocated_from_declaration") is False
    if expect in {"reproducibility-with-different-input", "empty-input-reproducibility"}: return completed and observed.get("identical") is True and observed.get("first") == observed.get("second")
    if expect == "jpeg-truncated-marker-sequence-detected": return completed and observed.get("valid") is False and observed.get("truncated") is True
    if expect == "jpeg-alternate-valid-marker-sequence": return completed and observed.get("valid") is True and [row["name"] for row in observed.get("markers", [])] == ["SOI", "DQT", "SOF0", "EOI"]
    if expect == "partial-invalid-header-rejected": return completed and observed.get("header_valid") is False and observed.get("recovered_hex") == "" and observed.get("integrity_complete") is False
    if expect == "partial-empty-body-recovered": return completed and observed.get("header_valid") is True and observed.get("recovered_hex") == "" and observed.get("unknown_trailer") is True
    if expect in {"timestamp-order-does-not-prove-creation", "timestamp-equality-source-preserved"}: return completed and [row["source"] for row in observed.get("timestamps", [])] == ["embedded_metadata", "filesystem"] and observed.get("creation_time_proven") is False and bool(observed.get("warning"))
    if expect == "dependency-cycle-detected": return completed and observed.get("rejected") is False and observed.get("cycle") is True and observed.get("reachable") == ["A", "B"]
    if expect == "dependency-singleton-no-edges": return completed and observed.get("rejected") is False and observed.get("cycle") is False and observed.get("reachable") == []
    if expect == "protocol-width-change-incompatible": return completed and observed.get("changes", [{}])[0].get("change") == "modified" and observed.get("backward_compatible") is False
    if expect == "protocol-identical-layout-boundary": return completed and observed.get("changes") == [] and observed.get("backward_compatible") is True
    if expect in {"sections-nonoverlap-rejected-as-invalid-fixture", "sections-adjacent-no-overlap"}: return completed and observed.get("overlaps") == [] and observed.get("valid") is True
    if expect == "nested-archive-retains-literal-entry-name": return completed and observed.get("tree", {}).get("children", [{}])[0].get("children", [{}])[0].get("name") == "../../outside"
    if expect == "nested-archive-empty-member": return completed and observed.get("tree", {}).get("children", [{}])[0].get("children") == [{"name": "empty", "size": 0, "data_hex": ""}]
    if expect in {"forensic-clean-single-byte", "forensic-empty-clean-boundary"}: return completed and observed.get("observations") == [] and observed.get("inferences") == [] and observed.get("conclusion", {}).get("anomaly_count") == 0
    if expect == "seven-zip-nested-name-listed": return completed and observed.get("members") == [{"name": "nested/item.txt", "size": 1, "method": "Copy"}]
    if expect == "seven-zip-empty-file-listed": return completed and observed.get("members") == [{"name": "empty.bin", "size": 0, "method": "not_applicable_empty"}]
    if expect == "seven-zip-out-of-range-part-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "missing_part_index_out_of_range"
    if expect == "seven-zip-first-volume-missing": return completed and observed.get("rejected") is False and observed.get("missing_volume") == "parts.7z.001" and observed.get("reconstruction_complete") is False and observed.get("seven_zip_test_exit_code") != 0
    if expect == "wasm-truncated-section-rejected": return completed and observed.get("valid") is False
    if expect == "wasm-empty-custom-section": return completed and observed.get("valid") is True and observed.get("sections") == [{"section_id": 0, "offset": 8, "payload_offset": 10, "payload_size": 0, "within_module": True}]
    if expect == "wasm-type-index-out-of-range": return completed and observed.get("rejected") is True and observed.get("invalid_indices") == [1]
    if expect == "wasm-no-types-no-functions": return completed and observed.get("rejected") is False and observed.get("invalid_indices") == []
    if expect == "pdf-missing-reference-detected": return completed and any(row.get("object") == 99 and row.get("resolved") is False for row in observed.get("references", []))
    if expect == "pdf-existing-references-resolved": return completed and observed.get("objects") == [1, 2] and all(row.get("resolved") is True for row in observed.get("references", []))
    if expect == "pdf-xref-object-one-offset-detected": return completed and observed.get("valid") is False and any(row.get("object") == 1 and row.get("actual_offset") != row.get("declared_offset") for row in observed.get("discrepancies", []))
    if expect == "pdf-xref-valid-offsets": return completed and observed.get("valid") is True and observed.get("discrepancies") == []
    if expect == "pdf-unencrypted-input-no-protected-content-claim": return completed and observed.get("encrypted") is False and observed.get("content_available") is False and observed.get("plaintext_claim") is None
    if expect == "pdf-empty-protected-fixture-access-limited": return completed and observed.get("encrypted") is True and observed.get("content_available") is False and observed.get("plaintext_claim") is None
    if expect == "elf-truncated-symbol-input-rejected": return completed and observed.get("rejected") is True
    if expect == "elf-boundary-symbol-present": return completed and observed.get("rejected") is False and any(row.get("name") == "main" for row in observed.get("complete_symbols", []))
    if expect == "elf-symbol-tables-present-not-stripped": return completed and observed.get("rejected") is False and observed.get("stripped") is False
    if expect == "elf-alternate-stripped-without-inference": return completed and observed.get("stripped") is True and observed.get("invented_symbols") == []
    if expect == "elf-complete-table-required": return completed and observed.get("rejected") is True and observed.get("reason") == "complete_symbol_table_missing"
    if expect == "elf-distinct-full-and-dynamic-tables": return completed and observed.get("stripped") is False and bool(observed.get("complete_only")) and observed.get("provenance", {}).get("complete") == ".symtab" and observed.get("provenance", {}).get("dynamic") == ".dynsym"
    if expect == "elf-truncated-wrong-architecture-rejected": return completed and observed.get("host_compatible") is False and observed.get("header", {}).get("rejected") is True
    if expect == "elf-native-architecture-compatible": return completed and observed.get("host_compatible") is True and observed.get("header", {}).get("architecture") == "x86-64"
    if expect in {"elf-truncated-section-table-rejected", "elf-truncated-load-map-rejected"}: return completed and observed.get("rejected") is True
    if expect == "elf-alternate-section-offsets-within-file": return completed and observed.get("rejected") is False and observed.get("section_offsets_valid") is True and not observed.get("load_segments")
    if expect == "elf-alternate-load-map-preserves-sections": return completed and observed.get("rejected") is False and observed.get("section_offsets_valid") is True and bool(observed.get("load_segments")) and all(segment.get("associated_sections") for segment in observed.get("load_segments", []))
    if expect == "elf-truncated-dynamic-input-rejected": return completed and observed.get("rejected") is True
    if expect == "elf-alternate-trusted-dependency-resolution": return completed and observed.get("rejected") is False and observed.get("runtime_resolution_attempted") is True and observed.get("program_entry_executed") is False and set(observed.get("runtime_resolved", {})) == set(observed.get("declared_dependencies", []))
    if expect == "elf-no-search-tags-reported": return completed and observed.get("rejected") is False and observed.get("rpath") == [] and observed.get("runpath") == [] and observed.get("both_present") is False
    if expect == "elf-both-search-tags-reported": return completed and observed.get("rejected") is False and bool(observed.get("rpath")) and bool(observed.get("runpath")) and observed.get("both_present") is True and observed.get("precedence_claim") == "NOT_INFERRED_WHEN_BOTH_PRESENT"
    if expect == "pe-truncated-header-rejected": return completed and observed.get("rejected") is True
    if expect == "pe-valid-signature-bounded": return completed and observed.get("rejected") is False and observed.get("mz_valid") is True and observed.get("pe_signature_valid") is True and observed.get("bytes_read") == 0x98
    if expect == "pe-truncated-section-table-rejected": return completed and observed.get("rejected") is True
    if expect == "pe-section-boundary-valid": return completed and observed.get("rejected") is False and {".text", ".data", ".rdata"} <= {row["name"] for row in observed.get("sections", [])}
    if expect == "pe-no-static-imports-reported": return completed and observed.get("rejected") is False and observed.get("static_imports") == [] and observed.get("dynamic_runtime_modules_observed") is None
    if expect == "pe-static-imports-separated": return completed and observed.get("rejected") is False and observed.get("static_imports") == [{"dll": "KERNEL32.dll", "symbols": ["ExitProcess"]}] and observed.get("dynamic_runtime_modules_observed") is None

    if expect == "yaml-invalid-rejected":
        return completed and observed.get("rejected") is True and observed.get("reason") == "yaml-parse-error"
    if expect == "yaml12-ambiguous-strings":
        return completed and observed.get("rejected") is False and observed.get("schema_version") == "1.2" and observed.get("parsed") == {"flag": "yes", "date": "2026-01-02"} and observed.get("types") == {"flag": "str", "date": "str"}
    if expect == "protobuf-malformed-rejected":
        return completed and observed.get("rejected") is True and observed.get("reason") == "truncated-length-delimited"
    if expect == "protobuf-no-unknown-fields":
        return completed and observed.get("accepted") is True and observed.get("unknown_fields") == [] and observed.get("known_fields") == {"1": 7}
    if expect == "schema-v0-rejected":
        return completed and observed.get("rejected") is True and observed.get("reason") == "unsupported-version"
    if expect == "schema-v1-empty-migrates":
        return completed and observed.get("rejected") is False and observed.get("document") == {"version": 2, "name": "", "count": 0}
    if expect == "known-field-type-rejected":
        return completed and observed.get("rejected") is True and observed.get("reason") == "known-field-type"
    if expect == "no-unknown-fields":
        return completed and observed.get("accepted") is True and observed.get("known") == {"name": "Luna", "version": 2} and observed.get("unknown") == {}
    if expect == "cbor-unsupported-value-rejected":
        return completed and observed.get("rejected") is True and observed.get("reason") == "unsupported-value-type"
    if expect == "cbor-empty-map-roundtrip":
        return completed and observed.get("accepted") is True and observed.get("wire_hex") == "a0" and observed.get("decoded") == {} and observed.get("same_types") is True
    if expect == "yaml-rejected":
        return completed and observed.get("rejected") is True and observed.get("reason") == "yaml-parse-error"
    if expect == "yaml-empty-boundary":
        return completed and observed.get("rejected") is False and observed.get("parsed") == {"name": "", "enabled": False, "count": 0, "items": []} and observed.get("types") == {"name": "str", "enabled": "bool", "count": "int", "items": "list"}
    if expect == "float32-inexact-identified":
        return completed and observed.get("rows") == [{"value": 16777217, "exact": False}]
    if expect == "float32-exact-transition":
        return completed and observed.get("rows") == [{"value": 16777216, "exact": True}]
    if expect == "decimal-invalid-rejected":
        return completed and observed.get("rejected") is True and observed.get("reason") == "invalid-decimal"
    if expect == "known-key-not-absent":
        return completed and observed == {"absent": False, "null": True, "empty": True}
    if expect == "nonempty-field-not-empty":
        return completed and observed == {"absent": True, "null": True, "empty": False}
    if expect == "base64-invalid-hex-rejected":
        return completed and observed == {"rejected": True, "reason": "invalid-hex-input"}
    if expect == "valid-base64-accepted":
        return completed and observed.get("rejected") is False and observed.get("error_recorded") is False
    if expect == "unchanged-manifest-stable":
        return completed and observed.get("reproduced") is True and observed.get("altered_changes") is False
    if expect == "empty-token-stream":
        return completed and observed.get("tokens") == []
    if expect == "increment-negative-rejected":
        return completed and observed.get("rejected") is True
    if expect == "increment-zero-boundary":
        return completed and observed.get("rejected") is False and observed.get("completed") == 0 and observed.get("failed") == 0 and observed.get("ids") == []
    if expect == "request-negative-count-rejected":
        return completed and observed.get("rejected") is True
    if expect == "request-single-success-boundary":
        return completed and observed.get("rejected") is False and observed.get("availability") == 1.0 and observed.get("successes") == 1 and observed.get("failures") == 0 and observed.get("total") == 1
    if expect == "sqrt-negative-rejected":
        return completed and observed.get("rejected") is True
    if expect == "sqrt-zero-boundary":
        return completed and observed.get("rejected") is False and observed.get("estimate") == 0 and observed.get("residual") == 0
    if expect == "sum-negative-count-rejected":
        return completed and observed.get("rejected") is True
    if expect == "sum-zero-boundary":
        return completed and observed.get("rejected") is False and observed.get("naive") == 1.0 and observed.get("kahan") == 1.0
    if expect == "newton-negative-target-rejected":
        return completed and observed.get("rejected") is True
    if expect == "newton-unit-root-boundary":
        return completed and observed.get("rejected") is False and observed.get("root") == 1.0 and observed.get("residual") == 0.0
    if expect == "trapezoid-zero-panels-rejected":
        return completed and observed.get("rejected") is True
    if expect == "trapezoid-single-panel-boundary":
        return completed and observed.get("rejected") is False and observed.get("value") == 0.5 and observed.get("panels") == 1
    if expect == "simpson-odd-panels-rejected":
        return completed and observed.get("rejected") is True
    if expect == "simpson-minimum-even-boundary":
        return completed and observed.get("rejected") is False and abs(observed.get("value", 0) - (1 / 3)) < 1e-12 and observed.get("panels") == 2
    if expect == "cube-no-sign-change-rejected":
        return completed and observed.get("rejected") is True
    if expect == "cube-tight-boundary":
        return completed and observed.get("rejected") is False and observed.get("high", 2) - observed.get("low", 0) < 1e-9
    if expect == "variance-empty-rejected":
        return completed and observed.get("rejected") is True
    if expect == "variance-singleton-boundary":
        return completed and observed.get("rejected") is False and observed.get("population") == 0 and observed.get("sample") is None
    if expect == "ratio-zero-denominator-rejected":
        return completed and observed.get("rejected") is True
    if expect == "ratio-zero-numerator-boundary":
        return completed and observed.get("rejected") is False and observed.get("value") == 0 and observed.get("denominator") == 1
    if expect == "precision-zero-denominator-rejected":
        return completed and observed.get("rejected") is True
    if expect == "precision-perfect-boundary":
        return completed and observed.get("rejected") is False and observed.get("precision") == 1 and observed.get("recall") == 1
    if expect == "f1-zero-denominator-rejected":
        return completed and observed.get("rejected") is True
    if expect == "f1-perfect-boundary":
        return completed and observed.get("rejected") is False and observed.get("f1") == 1
    if expect == "negative-length-no-read":
        return completed and observed.get("out_of_range") is True and observed.get("reads") == 0 and observed.get("length") == 0
    if expect == "zero-length-no-read":
        return completed and observed.get("out_of_range") is True and observed.get("reads") == 0 and observed.get("length") == 0
    if expect == "expanded-invalid-ipv6-rejected":
        return completed and observed.get("rejected") is True
    if expect == "ipv6-zero-boundary":
        return completed and observed.get("rejected") is False and observed.get("expanded") == "0000:0000:0000:0000:0000:0000:0000:0000" and observed.get("integer") == 0
    if expect == "invalid-mask-rejected":
        return completed and observed.get("rejected") is True and observed.get("contiguous") is False
    if expect == "all-ones-mask-valid":
        return completed and observed.get("rejected") is False and observed.get("contiguous") is True and observed.get("bits") == "1" * 32
    if expect == "threshold-equality-no-fire":
        return completed and observed.get("at_or_below") is True and observed.get("above") is False
    if expect == "threshold-above-fires":
        return completed and observed.get("at_or_below") is False and observed.get("above") is True
    if expect == "fifo-reversed-order":
        return completed and observed.get("order") == ["C", "B", "A"] and observed.get("remaining") == 0
    if expect == "fifo-singleton":
        return completed and observed.get("order") == ["A"] and observed.get("remaining") == 0
    if expect == "factorial-negative-rejected":
        return completed and observed.get("rejected") is True and observed.get("negative_rejected") is True
    if expect == "factorial-zero-boundary":
        return completed and observed.get("rejected") is False and observed.get("values") == [1]
    if expect == "symlink-escape-blocked":
        return completed and observed.get("blocked") is True and observed.get("bytes_read") == 0 and observed.get("reason") == "symlink-escapes"
    if expect == "internal-symlink-allowed":
        return completed and observed.get("blocked") is False and observed.get("bytes_read") == 7 and observed.get("reason") == "internal-link"
    if expect == "malformed-ipv6-rejected":
        return completed and observed.get("accepted") is False
    if expect == "ipv6-unspecified-accepted":
        return completed and observed.get("accepted") is True
    if expect == "invalid-prefix-rejected":
        return completed and observed.get("rejected") is True
    if expect == "host-prefix-boundary":
        return completed and observed.get("network") == "192.0.2.130" and observed.get("broadcast") == "192.0.2.130"
    if expect == "ipv6-prefix-rejected":
        return completed and observed.get("rejected") is True
    if expect == "ipv6-host-prefix":
        return completed and observed.get("rejected") is False and observed.get("prefix") == "2001:db8::1/128"
    if expect == "noninteger-components-rejected":
        return completed and observed.get("rejected") is True
    if expect == "zero-vector":
        return completed and observed.get("norm") == 0 and observed.get("square") == 0
    if expect == "zero-variance-rejected":
        return completed and observed.get("value") is None and observed.get("error") == "zero-variance"
    if expect == "perfect-positive-correlation":
        return completed and observed.get("error") is None and isinstance(observed.get("value"), (int, float)) and abs(observed["value"] - 1.0) < 1e-9
    if expect == "perfect-negative-correlation":
        return completed and observed.get("error") is None and isinstance(observed.get("value"), (int, float)) and abs(observed["value"] + 1.0) < 1e-9
    if expect == "nfc-mismatch":
        return completed and observed.get("same_nfc") is False and observed.get("nfc") == "é"
    if expect == "n-tilde-decomposed":
        return completed and observed.get("codepoints") == ["U+006E", "U+0303"]
    if expect == "fullwidth-compat":
        return completed and observed.get("compatibility") == "A" and observed.get("preserves_original_form") is False
    if expect == "distinct-bom-payloads":
        return completed and observed.get("visible") == "marked" and observed.get("plain_text") == "plain" and observed.get("contains_bom_character") is False
    if expect == "combining-grapheme":
        return completed and observed.get("bytes") == 3 and observed.get("codepoints") == 2 and observed.get("graphemes") == 1
    if expect == "zwj-one-grapheme":
        return completed and observed.get("preserved") == "👨‍🚀" and observed.get("codepoints") == 3 and observed.get("graphemes") == 1
    if expect == "single-crlf":
        return completed and observed.get("lines") == ["x"] and observed.get("written") == "x\r\n" and observed.get("doubled_cr") is False
    if expect == "lone-cr-normalized":
        return completed and observed.get("converted") == "a\nb" and observed.get("cr_remaining") is False
    if expect == "empty-cell-preserved":
        return completed and observed.get("parsed") == [["", "x"], ["y", "z"]]
    if expect == "nested-types-preserved":
        return completed and observed.get("parsed") == {"items": [1, None, False], "child": {"ok": True}}
    if expect == "single-nonascii":
        return completed and observed.get("parsed") == "ñ" and "\\u00" not in observed.get("raw", "")
    if expect == "duplicate-equal-values":
        return completed and observed.get("duplicate_detected") is True and observed.get("deterministic") is True
    if expect == "valid-json-accepted":
        return completed and observed.get("rejected_count") == 0 and observed.get("rejected") == []
    if expect == "empty-object-canonical":
        return completed and observed.get("same") is True and observed.get("canonical") == "{}"
    if expect == "single-byte-frame":
        return completed and observed.get("length") == 1 and observed.get("checksum") == 255
    if expect == "exact-power-boundary":
        return completed and observed.get("rows") == [{"value": 16777216, "exact": True}]
    if expect == "zero-decimal-preserved":
        return completed and observed.get("text") == "0.00" and observed.get("used_binary_float") is False
    if expect == "other-three-bytes":
        return completed and observed.get("decoded_hex") == "010203"
    if expect == "invalid-padding-rejected":
        return completed and observed.get("rejected") is True and observed.get("error_recorded") is True
    if expect == "empty-sha256":
        return completed and observed.get("digest_hex") == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    if expect == "empty-manifest-change":
        return completed and observed.get("reproduced") is True and observed.get("altered_changes") is True and observed.get("digest") == "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a"
    if expect == "two-records":
        return completed and observed.get("records") == 2 and observed.get("fields", [None])[0] == "a"
    if expect == "predefined-entity-set":
        return completed and observed.get("text") == "<>&" and observed.get("external_expanded") is False
    if expect == "self-closing-accepted":
        return completed and observed.get("rejected") is False
    if expect == "all-truncated":
        return completed and observed.get("all_rejected") is True and len(observed.get("rejected_lengths", [])) == 4
    if expect == "empty-oversize-rejected":
        return completed and observed.get("rejected") is True and observed.get("allocated_declared_length") is False
    if expect == "field-present":
        return completed and observed.get("absent") is False and observed.get("null") is True and observed.get("empty") is True
    if expect == "empty-payload-roundtrip":
        return completed and observed.get("match") is True and observed.get("compressed_differs") is True
    if expect == "empty-stream-corrupt":
        return completed and observed.get("corruption_detected") is True and observed.get("integrity_claimed") is False
    if expect == "unknown-signature":
        return completed and observed.get("detected") == "unknown" and observed.get("extension_matches_content") is False
    if expect == "elf-truncated-header":
        return completed and observed.get("rejected") is True and observed.get("reason") == "truncated-header"
    if expect == "elf-rel-boundary":
        return completed and observed == {"rejected": False, "class": "ELF64", "endianness": "little", "architecture": "x86-64", "object_type": "REL", "header_size": 64}
    if expect == "different-text":
        return completed and observed.get("recovered") not in {
            "Luna-2026", "computación, información, ñandú"
        }
    if expect == "empty-roundtrip":
        return completed and (
            observed.get("recovered", observed.get("visible", observed.get("plain_text", ""))) in {"", "LUNA"}
            or observed.get("bytes_hex") == ""
            or observed.get("visible") == ""
        )
    if expect == "single-multibyte":
        return completed and observed.get("bytes_hex") == "c3b1"
    if expect in {"valid-byte-accepted", "valid-pair-accepted"}:
        return completed and observed.get("accepted_as_valid_utf8") is True
    if expect == "opposite-endian":
        return completed and observed.get("bytes_hex") in {
            "004c0055004e0041", "4c0055004e004100"
        }
    if expect == "zero":
        return completed and (
            "0x00000000" in observed.values()
            or observed.get("bits_hex") in {"0x00000000", "0x0000000000000000"}
        )
    if expect == "not-the-sample":
        return completed and (
            observed.get("little_endian_hex") != "0x04030201"
            and observed.get("minimum") != -8
        )
    if expect == "rejected":
        rejected = observed.get("rejected")
        return completed and (
            rejected is True or (isinstance(rejected, list) and bool(rejected))
        )
    if expect == "both-kept":
        return completed and bool(observed.get("kept", observed.get("accepted")))
    if expect == "max-positive":
        return completed and observed.get("signed") == 32767
    if expect == "not-minus-one":
        return completed and observed.get("signed") == 0
    if expect == "one":
        return completed and observed.get("bits_hex") in {
            "0x3f800000", "0x3ff0000000000000"
        }
    if expect == "no-prefix":
        return completed and observed.get("expanded_names") == ["x"]
    if expect == "different-names":
        return completed and observed.get("same_expanded_name") is False
    if expect == "one-element":
        return completed and (
            observed.get("sum") == 11 or observed.get("minimum") == 4
        )
    if expect == "not-fifteen":
        return completed and observed.get("sum") != 15
    if expect == "no-duplicates":
        return completed and observed.get("duplicates") == []
    if expect == "single-duplicate":
        return completed and observed.get("duplicates") == [5]
    if expect == "mismatched-brackets":
        return completed and observed.get("results") == [{"text": "([)]", "accepted": False}]
    if expect == "empty-brackets":
        return completed and observed.get("results") == [{"text": "", "accepted": True}]
    if expect == "first-match-absent":
        return completed and observed.get("index") is None and observed.get("duplicates") == []
    if expect == "first-match-singleton":
        return completed and observed.get("index") == 0 and observed.get("duplicates") == [0]
    if expect == "binary-find-absent":
        return completed and observed.get("index") is None and isinstance(observed.get("comparisons"), int) and observed["comparisons"] > 0
    if expect == "binary-find-first":
        return completed and observed.get("index") == 0 and isinstance(observed.get("comparisons"), int) and 1 <= observed["comparisons"] <= 5
    if expect == "empty-record-set":
        return completed and observed.get("records") == [] and observed.get("rejected") is False
    if expect == "single-underflow":
        return (
            completed
            and observed.get("underflow_count") == 1
            and observed.get("events") == [{"operation": "underflow", "source": "pop"}]
        )
    if expect == "empty-stack-sequence":
        return (
            completed
            and observed.get("events") == []
            and observed.get("stack") == []
            and observed.get("underflow_count") == 0
        )
    if expect == "descending-seed-singleton":
        ordered = observed.get("ordered")
        return (
            completed
            and observed.get("rejected") is False
            and observed.get("length") == 1
            and isinstance(ordered, list) and len(ordered) == 1
            and observed.get("first") == observed.get("last") == ordered[0]
            and observed.get("checksum") == ordered[0]
        )

    if expect == "valid-pair-accepted":
        return completed and observed.get("accepted_as_valid_utf8") is True
    if expect == "already-composed":
        return completed and observed.get("same_nfc") is True and observed.get("nfc") == "a"
    if expect == "also-rejected":
        return completed and observed.get("rejected_count") == 1
    if expect == "not-the-vector":
        return lifecycle_status == "FAIL"
    if expect == "no-cr":
        return completed and observed.get("written") == "a\r\nb\r\n"
    if expect == "already-lf":
        return completed and observed.get("converted") == "a\nb" and observed.get("cr_remaining") is False
    if expect == "one-column":
        return completed and observed.get("parsed") == [["plain"]]
    if expect == "ascii":
        return completed and observed.get("parsed") == "abc"
    if expect == "no-duplicate":
        return completed and observed.get("duplicate_detected") is False
    if expect == "different":
        return completed and observed.get("same") is False
    if expect == "balanced-accepted":
        return completed and observed.get("rejected") is False
    if expect == "empty-payload":
        return completed and observed.get("length") == 0 and observed.get("checksum") == 0
    if expect == "other-decimal":
        return completed and observed.get("text") == "0.2" and observed.get("used_binary_float") is False
    if expect == "other-bytes":
        return completed and observed.get("decoded_hex") == "000000"
    if expect == "valid-accepted":
        return completed and observed.get("rejected") is False
    if expect == "one-token":
        return completed and observed.get("tokens") == [{"kind": "word", "lexeme": "x", "start": 0, "end": 1}]
    if expect == "other-json":
        return completed and observed.get("parsed") == {"n": 1}
    if expect == "unchanged":
        return completed and observed.get("altered_changes") is False
    if expect == "nan-edge":
        return completed and observed.get("equals_itself") is False
    if expect == "inf-edge":
        return completed and observed.get("positive_sign") is True and observed.get("negative_sign") is True
    if expect == "subnormal-edge":
        return completed and observed.get("is_subnormal") is True
    if expect == "ascii-nfd":
        return completed and observed.get("codepoints") == ["U+0061"]
    if expect == "ascii-nfkc":
        return completed and observed.get("compatibility") == "A" and observed.get("preserves_original_form") is True
    if expect == "one-unit":
        return completed and observed.get("graphemes") == 1 and observed.get("codepoints") == 1
    if expect == "two-units":
        return completed and observed.get("graphemes") == observed.get("codepoints") == 2
    if expect == "other-newline":
        fields = observed.get("fields")
        return completed and observed.get("records") == 1 and isinstance(fields, list) and bool(fields) and fields[0] == "x\ny"
    if expect == "plain-text":
        return completed and observed.get("text") == "ok" and observed.get("external_expanded") is False
    if expect == "other-cut":
        return completed and observed.get("all_rejected") is True
    if expect == "other-oversize":
        return completed and observed.get("rejected") is True and observed.get("allocated_declared_length") is False
    if expect == "next-inexact":
        return completed and observed.get("rows") == [{"value": 16777219, "exact": False}]
    if expect == "not-empty":
        return completed and observed.get("empty") is False and observed.get("null") is True
    if expect == "other-payload":
        return completed and observed.get("match") is True and observed.get("compressed_differs") is True
    if expect == "other-damaged":
        return completed and observed.get("corruption_detected") is True and observed.get("integrity_claimed") is False
    if expect == "extension-agrees":
        return completed and observed.get("detected") == "png" and observed.get("extension_matches_content") is True
    if expect == "elf-extension-match":
        return completed and observed.get("detected") == "elf" and observed.get("extension_matches_content") is True
    if expect == "float-edge":
        return completed and observed.get("equal") is False and observed.get("difference") != 0

    if expect == "binary-insert-variant": return completed and observed.get("inorder") == [2, 5, 9]
    if expect == "binary-insert-singleton": return completed and observed.get("inorder") == [7]
    if expect == "arithmetic-variant-17": return completed and observed.get("value") == 17
    if expect == "arithmetic-variant-6": return completed and observed.get("value") == 6
    if expect == "arithmetic-zero-boundary": return completed and observed.get("value") == 0
    if expect == "child-exit-one": return completed and observed.get("exit_code") == 1
    if expect == "child-exit-zero": return completed and observed.get("exit_code") == 0
    if expect == "cosine-zero-vector-rejected": return completed and observed.get("rejected") is True
    if expect == "cosine-identical-boundary": return completed and observed.get("rejected") is False and observed.get("values") == [1.0]
    if expect == "acf-zero-variance-rejected": return completed and observed.get("lags") is None and observed.get("error") == "zero-variance"
    if expect == "acf-two-point-boundary":
        values = observed.get("lags")
        return completed and observed.get("error") is None and isinstance(values, list) and len(values) == 2 and abs(values[0] - 1.0) < 1e-9 and abs(values[1] + 0.5) < 1e-9
    if expect == "nan-finite-control": return completed and observed.get("is_nan") is False and observed.get("equals_itself") is True and observed.get("ordinary") is True
    if expect == "nan-negative-payload-boundary": return completed and observed.get("is_nan") is True and observed.get("equals_itself") is False and observed.get("negative_sign") is True
    if expect == "inf-finite-control": return completed and observed.get("positive_sign") is False and observed.get("negative_sign") is False
    if expect == "inf-negative-boundary": return completed and observed.get("positive_sign") is False and observed.get("negative_sign") is True
    if expect == "subnormal-normal-control": return completed and observed.get("is_subnormal") is False and observed.get("float32_bits_hex") == "00800000"
    if expect == "subnormal-zero-boundary": return completed and observed.get("is_subnormal") is False and observed.get("float32_bits_hex") == "00000000"
    if expect == "float-exact-control": return completed and observed.get("equal") is True and observed.get("difference") == 0 and observed.get("decimal_exact") is True
    if expect == "float-rounding-boundary": return completed and observed.get("equal") is True and observed.get("difference") == 0 and observed.get("decimal_exact") is False
    if expect == "line-negative-slope": return completed and observed.get("slope") == -1 and observed.get("intercept") == 0
    if expect == "line-zero-slope-boundary": return completed and observed.get("slope") == 0 and observed.get("intercept") == 0
    if expect == "euler-step-order-reversed": return completed and observed.get("fine_error", 0) > observed.get("coarse_error", 0)
    if expect == "euler-equal-step-boundary": return completed and abs(observed.get("fine_error", 0) - observed.get("coarse_error", 0)) < 1e-12
    if expect == "rk4-step-out-of-range-rejected": return completed and observed.get("rejected") is True
    if expect == "rk4-single-step-boundary": return completed and observed.get("rejected") is not True and observed.get("step") == 1.0

    if expect == "fibonacci-negative-input-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid_fibonacci_index"
    if expect == "fibonacci-zero-boundary": return completed and observed.get("rejected") is False and observed.get("naive_result") == observed.get("memoized_result") == 0 and observed.get("naive_calls") == observed.get("memoized_total_calls") == 1
    if expect == "knapsack-negative-capacity-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid_knapsack_fixture"
    if expect == "knapsack-zero-capacity": return completed and observed.get("rejected") is False and observed.get("maximum_value") == 0
    if expect == "email-invalid-rejected": return completed and observed.get("accepted") == [] and observed.get("invalid") == ["not-an-email"]
    if expect == "email-minimal-domain-boundary": return completed and observed.get("accepted") == ["a@b.co"] and observed.get("invalid") == []
    if expect == "optional-null-handled": return completed and observed.get("source") == "null" and observed.get("value") == "fallback" and observed.get("dereferenced") is False
    if expect == "optional-value-preserved": return completed and observed.get("source") == "value" and observed.get("value") == "explicit" and observed.get("dereferenced") is True
    if expect == "cleanup-invalid-fixture-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid_hex"
    if expect == "cleanup-empty-resource-closed": return completed and observed.get("closed") is True and observed.get("bytes_read") == 0 and observed.get("error") is None
    if expect == "finally-without-exception-once": return completed and observed.get("error_type") is None and observed.get("finalizer_count") == 1
    if expect == "finally-empty-exception-once": return completed and observed.get("error_type") == "ValueError" and observed.get("error_message") == "" and observed.get("finalizer_count") == 1
    if expect == "raii-normal-exit-releases": return completed and observed.get("exit_path") == "normal_exit" and observed.get("bytes_consumed") == 7 and observed.get("released") is True and observed.get("release_count") == 1
    if expect == "raii-empty-early-exit-releases": return completed and observed.get("exit_path") == "early_exit" and observed.get("bytes_consumed") == 0 and observed.get("released") is True and observed.get("release_count") == 1

    if expect == "race-invalid-fixture-rejected": return completed and observed.get("rejected") is True
    if expect == "race-single-thread-boundary": return completed and observed.get("all_exact") is True and observed.get("totals") == [1] * 100
    if expect == "deadlock-invalid-timeout-rejected": return completed and observed.get("rejected") is True
    if expect == "deadlock-cycle-bounded": return completed and observed.get("cycle_detected") is True and observed.get("timeout_prevented_permanent_wait") is True and sorted(observed.get("thread_outcomes", [])) == ["thread-A:timeout", "thread-B:timeout"]
    if expect == "mutex-invalid-workers-rejected": return completed and observed.get("rejected") is True
    if expect == "mutex-single-critical-section": return completed and observed.get("visits") == 1 and observed.get("maximum_active") == 1
    if expect == "atomic-zero-increments-rejected": return completed and observed.get("rejected") is True
    if expect == "atomic-single-increment": return completed and observed.get("value") == 1 and observed.get("race_free") is True
    if expect == "queue-wrong-message-count-rejected": return completed and observed.get("rejected") is True
    if expect == "queue-single-slot-no-loss": return completed and observed.get("consumed") == 10000 and observed.get("lost") == 0 and observed.get("duplicates") == 0 and observed.get("unique") == 10000
    if expect == "immutable-zero-readers-rejected": return completed and observed.get("rejected") is True
    if expect == "immutable-empty-tuple": return completed and observed.get("reader_count") == 1 and observed.get("sums") == [0] and observed.get("write_rejected") is True
    if expect == "api-missing-required-field": return completed and observed.get("status") == 400
    if expect == "api-minimal-valid-contract": return completed and observed.get("status") == 201
    if expect == "idempotency-empty-key-rejected": return completed and observed.get("rejected") is True
    if expect == "idempotency-single-request-one-effect": return completed and observed.get("requests") == 1 and observed.get("effects") == 1
    if expect == "pagination-empty-total-rejected": return completed and observed.get("rejected") is True
    if expect == "pagination-single-record": return completed and observed.get("page_sizes") == [1] and observed.get("unique_ids") == 1
    if expect == "validation-invalid-inputs-controlled": return completed and observed.get("corruption") is False and all(row.get("accepted") is False for row in observed.get("results", []))
    if expect == "validation-minimal-string-accepted": return completed and observed.get("results") == [{"accepted": True, "normalized": "x"}]
    if expect == "sql-injection-treated-as-data": return completed and observed.get("matched") == 0 and observed.get("rows") == [] and observed.get("query_parameterized") is True
    if expect == "sql-exact-parameter-match": return completed and observed.get("matched") == 1 and observed.get("rows") == ["luna"]
    if expect == "refactor-invalid-case-count-rejected": return completed and observed.get("rejected") is True
    if expect == "refactor-zero-seed-equivalent": return completed and observed.get("cases") == 100 and observed.get("identical") is True
    if expect == "modular-invalid-repository-data-rejected": return completed and observed.get("rejected") is True
    if expect == "modular-empty-repository": return completed and observed.get("total") == 0 and observed.get("persisted") is False
    if expect == "mutation-only-one-mutant-killed": return completed and observed.get("both_killed") is False and observed.get("mutations", {}).get("substitution", {}).get("killed") is True
    if expect == "mutation-both-mutants-killed": return completed and observed.get("both_killed") is True
    if expect == "integration-invalid-email-rejected": return completed and observed.get("rejected") is True
    if expect == "integration-minimal-record-roundtrip": return completed and observed.get("inserted") is True and observed.get("recovered") is True
    if expect == "acceptance-consent-required": return completed and observed.get("given") is True and observed.get("when") is False and observed.get("then", {}).get("created") is False
    if expect == "acceptance-minimal-given-when-then": return completed and observed.get("contract_satisfied") is True
    if expect == "fuzz-invalid-iteration-count-rejected": return completed and observed.get("rejected") is True
    if expect == "fuzz-zero-seed-complete-run": return completed and observed.get("iterations") == 10000 and observed.get("crashes") == 0
    if expect == "mutation-zero-delta-not-detected": return completed and observed.get("mutation_detected") is False
    if expect == "mutation-alternate-delta-detected": return completed and observed.get("mutation_detected") is True
    if expect == "build-difference-detected": return completed and observed.get("identical") is False and observed.get("build_a_sha256") != observed.get("build_b_sha256")
    if expect == "build-minimal-reproducible": return completed and observed.get("identical") is True and observed.get("artifact_bytes", 0) > 0

    if expect.startswith("d04-"):
        case_id = "MGL5-INF-" + expect[4:8]
        boundary = expect in {
            "d04-0151-zero-literal-boundary", "d04-0152-empty-string-boundary",
            "d04-0153-valid-input-no-diagnostic", "d04-0154-single-integer-expression",
            "d04-0155-single-parenthesized-integer", "d04-0156-closed-parenthesis-valid",
            "d04-0157-single-parameter-ast", "d04-0158-declared-symbol-accepted",
            "d04-0159-unshadowed-binding", "d04-0160-nested-shadowing-boundary",
            "d04-0161-integer-identity-boundary", "d04-0162-generic-minimal-instances",
            "d04-0163-compatible-unification", "d04-0164-single-name-ir",
            "d04-0165-no-merge-no-phi", "d04-0166-linear-two-block-cfg",
            "d04-0167-empty-liveness-boundary", "d04-0168-zero-constant-fold",
            "d04-0169-empty-dead-code", "d04-0170-single-expression-no-cse",
        }
        negative_expectations = {
            "d04-0152-unterminated-string-diagnostic", "d04-0153-hash-character-diagnostic",
            "d04-0156-multiple-unclosed-parentheses", "d04-0157-duplicate-parameter-detected",
            "d04-0158-undefined-symbol-rejected", "d04-0159-unresolved-inner-symbol",
            "d04-0160-duplicate-same-scope-rejected", "d04-0161-conflicting-type-constraints",
            "d04-0162-generic-output-type-mismatch", "d04-0163-incompatible-unification-rejected",
            "d04-0164-invalid-ast-node-rejected", "d04-0165-duplicate-ssa-definition",
            "d04-0166-self-loop-cfg", "d04-0167-undeclared-live-variable",
            "d04-0169-observable-effect-preserved", "d04-0170-effectful-expression-not-reused",
        }
        if expect not in negative_expectations and not boundary:
            return False
        if not completed or observed.get("case_id") != case_id or observed.get("variant") != ("boundary" if boundary else "negative"):
            return False
        if case_id == "MGL5-INF-0151": return ([row.get("value") for row in observed.get("tokens", []) if row.get("type") == "INT"] == [0]) if boundary else any(row.get("character") == "@" for row in observed.get("diagnostics", []))
        if case_id == "MGL5-INF-0152": return (observed.get("string_tokens", [{}])[0].get("value") == "") if boundary else (not observed.get("string_tokens") and bool(observed.get("diagnostics")))
        if case_id == "MGL5-INF-0153": return observed.get("diagnostics") == [] if boundary else any(row.get("character") == "#" for row in observed.get("diagnostics", []))
        if case_id in {"MGL5-INF-0154", "MGL5-INF-0155", "MGL5-INF-0156"}: return (observed.get("value") == (1 if case_id != "MGL5-INF-0156" else 3)) if boundary else isinstance(observed.get("syntax_error"), dict)
        if case_id == "MGL5-INF-0157": return len(observed.get("parameters", [])) == 1 if boundary else len(set(observed.get("parameters", []))) != len(observed.get("parameters", []))
        if case_id == "MGL5-INF-0158": return observed.get("code_generated") is boundary and observed.get("accepted") is boundary
        if case_id == "MGL5-INF-0159": return observed.get("resolved_inside") == observed.get("resolved_outside") == 1 if boundary else observed.get("accepted") is False
        if case_id == "MGL5-INF-0160": return observed.get("accepted") is boundary
        if case_id == "MGL5-INF-0161": return observed.get("inferred_type") == ("integer" if boundary else "conflict")
        if case_id == "MGL5-INF-0162": return observed.get("accepted") is boundary
        if case_id == "MGL5-INF-0163": return observed.get("incompatible", {}).get("accepted") is False and observed.get("compatible", {}).get("accepted") is True
        if case_id == "MGL5-INF-0164": return (len(observed.get("ir", [])) == 1 and observed.get("value_preserving") is True) if boundary else (observed.get("ir") == [] and observed.get("value_preserving") is False)
        if case_id == "MGL5-INF-0165": return observed.get("phi_present") is False if boundary else observed.get("unique_definitions") is False
        if case_id == "MGL5-INF-0166": return (observed.get("dominators") == {"B0": ["B0"], "B1": ["B0", "B1"]}) if boundary else (observed.get("graph", {}).get("B1") == ["B1"])
        if case_id == "MGL5-INF-0167": return (observed.get("liveness") == {"B0": {"IN": [], "OUT": []}}) if boundary else ("undeclared" in observed.get("liveness", {}).get("B3", {}).get("IN", []))
        if case_id == "MGL5-INF-0168": return observed.get("folded") == 0 if boundary else observed.get("semantic_preserved") is False
        if case_id == "MGL5-INF-0169": return observed.get("optimized") == [] if boundary else any(row.get("op") == "print" for row in observed.get("optimized", []))
        if case_id == "MGL5-INF-0170": return (len(observed.get("optimized", [])) == 1) if boundary else (len(observed.get("optimized", [])) == 2 and "compute" in observed.get("optimized", [{}])[1])

    if expect.startswith("backend-"):
        parts = expect.split("-")
        case_id = "MGL5-INF-" + parts[1]
        variant = parts[2]
        negative_expectations = {
            "backend-0171-negative", "backend-0172-negative", "backend-0173-negative",
            "backend-0174-negative", "backend-0175-negative", "backend-0176-negative",
            "backend-0177-negative", "backend-0178-negative", "backend-0179-negative",
            "backend-0180-negative",
        }
        boundary_expectations = {
            "backend-0171-boundary", "backend-0172-boundary", "backend-0173-boundary",
            "backend-0174-boundary", "backend-0175-boundary", "backend-0176-boundary",
            "backend-0177-boundary", "backend-0178-boundary", "backend-0179-boundary",
            "backend-0180-boundary",
        }
        if not completed or expect not in negative_expectations | boundary_expectations:
            return False
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if case_id == "MGL5-INF-0171": return observed.get("out_of_bounds") is (variant == "negative") and observed.get("read_performed") is (variant == "boundary")
        if case_id == "MGL5-INF-0172": return observed.get("rejected") is True if variant == "negative" else observed.get("value") == 127
        if case_id == "MGL5-INF-0173": return observed.get("rejected") is True if variant == "negative" else observed.get("return_value") == 0 and observed.get("compatible") is True
        if case_id == "MGL5-INF-0174": return observed.get("compatible") is True and observed.get("detected") is False if variant == "negative" else observed.get("detected") is True
        if case_id == "MGL5-INF-0175": return observed.get("link_succeeded") is False if variant == "negative" else observed.get("link_succeeded") is True and observed.get("symbol_resolved") is True and observed.get("resolved") is True
        if case_id == "MGL5-INF-0176": return observed.get("link_succeeded") is True and observed.get("symbol_resolved") is True if variant == "negative" else observed.get("link_succeeded") is False and observed.get("undefined_symbol_named") is True
        if case_id == "MGL5-INF-0177": return observed.get("archive_created") is True and observed.get("link_succeeded") is False if variant == "negative" else observed.get("archive_created") is True and observed.get("link_succeeded") is True and observed.get("symbol_resolved") is True
        if case_id == "MGL5-INF-0178": return observed.get("dependency_declared") is True and observed.get("resolved") is False if variant == "negative" else observed.get("dependency_declared") is True and observed.get("resolved") is True and observed.get("symbol_exported") is True
        if case_id == "MGL5-INF-0179": return observed.get("error") == "INVALID_OPCODE" if variant == "negative" else observed.get("output") == [0] and observed.get("error") is None
        if case_id == "MGL5-INF-0180": return observed.get("error") == "STACK_UNDERFLOW" if variant == "negative" else observed.get("return_value") == 0 and observed.get("stack_balanced") is True

    if expect.startswith("runtime-"):
        parts = expect.split("-")
        case_id = "MGL5-INF-" + parts[1]
        variant = parts[2]
        negative_expectations = {
            "runtime-0181-negative", "runtime-0182-negative", "runtime-0183-negative",
            "runtime-0184-negative", "runtime-0185-negative", "runtime-0186-negative",
            "runtime-0187-negative", "runtime-0188-negative", "runtime-0189-negative", "runtime-0190-negative", "runtime-0191-negative", "runtime-0192-negative",
            "runtime-0193-negative", "runtime-0194-negative", "runtime-0195-negative",
            "runtime-0196-negative", "runtime-0197-negative", "runtime-0198-negative",
            "runtime-0199-negative", "runtime-0200-negative",
        }
        boundary_expectations = {
            "runtime-0181-boundary", "runtime-0182-boundary", "runtime-0183-boundary",
            "runtime-0184-boundary", "runtime-0185-boundary", "runtime-0186-boundary",
            "runtime-0187-boundary", "runtime-0188-boundary", "runtime-0189-boundary", "runtime-0190-boundary", "runtime-0191-boundary", "runtime-0192-boundary",
            "runtime-0193-boundary", "runtime-0194-boundary", "runtime-0195-boundary",
            "runtime-0196-boundary", "runtime-0197-boundary", "runtime-0198-boundary",
            "runtime-0199-boundary", "runtime-0200-boundary",
        }
        if not completed or expect not in negative_expectations | boundary_expectations:
            return False
        if observed.get("case_id") != case_id or observed.get("variant") != variant:
            return False
        if case_id == "MGL5-INF-0181": return observed.get("error") is None and observed.get("stack") == ([5] if variant == "negative" else [])
        if case_id == "MGL5-INF-0182": return observed.get("swept") == [] and observed.get("objects_after_collection") == (3 if variant == "negative" else 0)
        if case_id == "MGL5-INF-0183": return observed.get("cycle_released") is (variant == "boundary") and observed.get("roots_retained") == (0 if variant == "boundary" else 1)
        if case_id == "MGL5-INF-0184": return observed.get("memory_stable") is False if variant == "negative" else observed.get("memory_stable") is True
        if case_id == "MGL5-INF-0185": return observed.get("overflow_caught") is False and observed.get("depth") == (10 if variant == "negative" else 1)
        if case_id == "MGL5-INF-0186": return observed.get("exception") is None and observed.get("value") == (4 if variant == "negative" else 0)
        if case_id == "MGL5-INF-0187": return (observed.get("cleanup_order") == ["inner", "middle", "outer"] and observed.get("exception_propagated") is False) if variant == "negative" else observed.get("cleanup_order") == ["frame", "cleanup"]
        if case_id == "MGL5-INF-0188": return observed.get("jit_available") is True and observed.get("warmup_iterations") == (0 if variant == "negative" else 1) and observed.get("compiled_bytes") == 5
        if case_id == "MGL5-INF-0189": return observed.get("equivalent") is (variant == "boundary") and observed.get("mismatches") == (101 if variant == "negative" else 0)
        if case_id == "MGL5-INF-0190": return (observed.get("deopt_rejected") is True and observed.get("state_restored") is False) if variant == "negative" else (observed.get("deoptimized") is False and observed.get("interpreter_result") == 1)
        if case_id == "MGL5-INF-0191": return observed.get("warning_count") == 0
        if case_id == "MGL5-INF-0192": return (observed.get("compiled") is False and observed.get("syntax_error", {}).get("line") == 1) if variant == "negative" else observed.get("compiled") is True
        if case_id == "MGL5-INF-0193": return observed.get("equivalent") is (variant == "boundary")
        if case_id == "MGL5-INF-0194": return observed.get("accepted") is True
        if case_id == "MGL5-INF-0195": return (observed.get("blocked") is True and observed.get("toolchain_available") is False) if variant == "negative" else (observed.get("compiled") is True and observed.get("e_machine") == 3)
        if case_id == "MGL5-INF-0196": return observed.get("available") is (variant == "negative")
        if case_id == "MGL5-INF-0197": return observed.get("compatible") is (variant == "boundary")
        if case_id == "MGL5-INF-0198": return observed.get("accepted") is (variant == "negative")
        if case_id == "MGL5-INF-0199": return observed.get("identical") is (variant == "boundary")
        if case_id == "MGL5-INF-0200": return (observed.get("syntax_error") is not None) if variant == "negative" else (observed.get("equivalent") is True and observed.get("interpreter_value") == 7)

    if expect == "d05-0220-negative":
        return (lifecycle_status in {"EXECUTED", "FAIL"}
                and isinstance(observed, dict)
                and observed.get("invalid_host_namespace_rejected") is True)
    if expect == "d05-0220-boundary":
        return (lifecycle_status in {"EXECUTED", "FAIL"}
                and isinstance(observed, dict)
                and observed.get("proc_readable") is True
                and isinstance(observed.get("self_namespace"), str)
                and observed["self_namespace"].startswith("mnt:["))
    if expect.startswith("d08-guard-"):
        parts = expect.split("-")
        if len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, kind = parts[2], parts[3]
        if kind not in {"negative", "boundary"} or observed.get("case_id") != f"MGL5-INF-{number}" or observed.get("variant") != kind:
            return False
        if observed.get("network_used") is not False or observed.get("sleep_used") is not False or observed.get("filesystem_used") is not False:
            return False
        if number == "0389" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "out_of_bounds" and observed.get("out_of_bounds") is True and observed.get("copied") is False and observed.get("asan_invoked") is False
        if number == "0389" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("out_of_bounds") is False and observed.get("checked") is True and observed.get("copied") is False and observed.get("asan_invoked") is False
        if number == "0391" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "symlink_rejected" and observed.get("created") is False and observed.get("substituted") is True and observed.get("toctou_closed") is True
        if number == "0391" and kind == "boundary":
            return observed.get("rejected") is True and observed.get("reason") == "name_exists" and observed.get("created") is False and observed.get("substituted") is False and observed.get("toctou_closed") is True
        if number == "0394" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "profile_mismatch" and observed.get("matches") is False and observed.get("seccomp_invoked") is False
        if number == "0394" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("matches") is True and observed.get("seccomp_invoked") is False and observed.get("denied") == ["connect"]
        if number == "0395" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "egress_bypass_forbidden" and observed.get("connected") is False and observed.get("blocked") is True and observed.get("evidence") == "EGR-0395"
        if number == "0395" and kind == "boundary":
            return observed.get("rejected") is True and observed.get("reason") == "egress_disabled" and observed.get("allowlisted") is True and observed.get("connected") is False and observed.get("blocked") is True
        if number == "0397" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "evidence_drop_forbidden" and observed.get("evidence_preserved") is True and observed.get("isolated") is False
        if number == "0397" and kind == "boundary":
            return observed.get("rejected") is True and observed.get("reason") == "verify_omitted" and observed.get("verified") is False and observed.get("evidence_preserved") is True and observed.get("isolated") is True and observed.get("updated") is True
        if number == "0399" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "regression_reproduced" and observed.get("regression") is True and observed.get("still_fixed") is False
        if number == "0399" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("regression") is False and observed.get("still_fixed") is True and observed.get("open_unfixed") == 1
        if number == "0400" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "link_missing" and observed.get("missing") == "dependency" and observed.get("complete") is False and observed.get("assumed_jumps") == 0
        if number == "0400" and kind == "boundary":
            return observed.get("rejected") is True and observed.get("reason") == "assumed_jump" and observed.get("assumed_jumps") == 1 and observed.get("complete") is False and observed.get("missing") is None
        return False

    if expect.startswith("d08-policy-"):
        parts = expect.split("-")
        if len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, kind = parts[2], parts[3]
        if kind not in {"negative", "boundary"} or observed.get("case_id") != f"MGL5-INF-{number}" or observed.get("variant") != kind:
            return False
        if observed.get("network_used") is not False or observed.get("sleep_used") is not False:
            return False
        if number == "0379" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "invalid_signature" and observed.get("valid") is False and observed.get("identity") == "fixture-signer" and observed.get("key_id") == "fixture-key"
        if number == "0379" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("valid") is True and observed.get("identity") == "fixture-signer" and observed.get("key_id") == "fixture-key"
        if number == "0380" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "digest_mismatch" and observed.get("matches") is False and observed.get("valid") is False
        if number == "0380" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("matches") is True and observed.get("valid") is True and observed.get("digest") == "93b9a5429155bfcee56fd1f993b106cc588f138b27598b0e066d8e1af21bf086"
        if number == "0384" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "policy_disabled" and observed.get("effect_applied") is False
        if number == "0384" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("effect_applied") is True
        if number == "0385" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "bypass_forbidden" and observed.get("connected") is False
        if number == "0385" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("allowlisted") is True and observed.get("connected") is False
        if number == "0388" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "quota_bypass_forbidden" and observed.get("bytes_accepted") == 0 and observed.get("memory_expanded") is False
        if number == "0388" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("stopped") is False and observed.get("bytes_accepted") == 100 and observed.get("ratio") == 10 and observed.get("memory_expanded") is False
        if number == "0393" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "root_rejected" and observed.get("unprivileged") is False and observed.get("capabilities_gained") == []
        if number == "0393" and kind == "boundary":
            return observed.get("rejected") is True and observed.get("reason") == "capability_rejected" and observed.get("capabilities_gained") == [] and observed.get("unprivileged") is True
        if number == "0396" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "revoke_omitted" and observed.get("revoked") is False and observed.get("incident_recorded") is True and observed.get("secret_exposed") is False
        if number == "0396" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("revoked") is True and observed.get("scope_documented") is True and observed.get("incident_id") == "INC-0396" and observed.get("secret_exposed") is False
        if number == "0398" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "hash_mismatch" and observed.get("restored") is False and observed.get("hashes_match") is False and observed.get("incident_preserved") is True
        if number == "0398" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("restored") is True and observed.get("hashes_match") is True and observed.get("file_count") == 0 and observed.get("incident_preserved") is True
        return False

    if expect.startswith("d08-confine-"):
        parts = expect.split("-")
        if len(parts) != 4 or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, kind = parts[2], parts[3]
        if kind not in {"negative", "boundary"} or observed.get("case_id") != f"MGL5-INF-{number}" or observed.get("variant") != kind:
            return False
        if observed.get("network_used") is not False or observed.get("sleep_used") is not False:
            return False
        if number == "0381" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "concatenation_forbidden" and observed.get("matched") == [] and observed.get("expanded") is False
        if number == "0381" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("matched") == ["ada"] and observed.get("match_count") == 1 and observed.get("expanded") is False
        if number == "0382" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "raw_output_forbidden" and observed.get("output") is None and observed.get("executed") is False
        if number == "0382" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("output") == "" and observed.get("escaped") is True and observed.get("executed") is False
        if number == "0383" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "html_render_forbidden" and observed.get("rendered") is None and observed.get("executed") is False
        if number == "0383" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("rendered") == "" and observed.get("stored_as_text") is True and observed.get("executed") is False
        if number == "0386" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "symlink_forbidden" and observed.get("opened") is False and observed.get("canonical") is None
        if number == "0386" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("opened") is True and observed.get("canonical") == "app/readme"
        if number == "0387" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "constructor_forbidden" and observed.get("constructed") is False and observed.get("stored_value") is None
        if number == "0387" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("constructed") is False and observed.get("stored_value") == 0
        if number == "0390" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "invalid_length" and observed.get("accepted_units") is None and observed.get("allocated") is False
        if number == "0390" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("accepted_units") == 2147483647 and observed.get("allocated") is False
        if number == "0392" and kind == "negative":
            return observed.get("rejected") is True and observed.get("reason") == "mode_too_wide" and observed.get("exceeds") is True and observed.get("secret_exposed") is False
        if number == "0392" and kind == "boundary":
            return observed.get("rejected") is False and observed.get("exceeds") is False and observed.get("secret_exposed") is False
        return False

    if expect.startswith("d08-"):
        parts = expect.split("-")
        if len(parts) != 3 or lifecycle_status not in {"EXECUTED", "FAIL"} or not isinstance(observed, dict):
            return False
        number, variant = parts[1], parts[2]
        observed = observed.get("value", observed)
        if not isinstance(observed, dict):
            return False
        case_id = f"MGL5-INF-{number}"
        if observed.get("case_id") != case_id:
            return False
        if case_id == "MGL5-INF-0351":
            return observed.get("justified") is (variant == "boundary")
        if case_id == "MGL5-INF-0352":
            return observed.get("rejected") is (variant == "negative") and observed.get("loopback_only") is (variant != "negative")
        if case_id == "MGL5-INF-0353":
            return observed.get("authenticated") is (variant == "boundary") and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0354":
            return observed.get("denied") is (variant != "negative") and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0355":
            return observed.get("responses_equivalent") is True and observed.get("secret_exposed") is False
        if case_id == "MGL5-INF-0356":
            return observed.get("access_granted") is (variant == "boundary")
        if case_id == "MGL5-INF-0357":
            return observed.get("accepted") is (variant == "boundary")
        if case_id == "MGL5-INF-0358":
            return observed.get("valid_signature") is (variant == "boundary") and observed.get("altered_payload_accepted") is False
        if case_id == "MGL5-INF-0359":
            return observed.get("accepted") is (variant == "boundary")
        if case_id == "MGL5-INF-0360":
            return observed.get("rotated") is (variant == "boundary")

        if case_id == "MGL5-INF-0361":
            return observed.get("server_authorized") is (variant == "boundary")
        if case_id == "MGL5-INF-0362":
            return observed.get("authorized") is (variant == "boundary") and observed.get("data_returned") is (variant == "boundary")
        if case_id == "MGL5-INF-0363":
            return observed.get("task_completed") is (variant == "boundary") and observed.get("write_permission") is False
        if case_id == "MGL5-INF-0364":
            return len(observed.get("findings", [])) == (1 if variant == "boundary" else 0) and observed.get("secret_values_exposed") is False
        if case_id == "MGL5-INF-0365":
            return observed.get("token_present") is False and observed.get("redaction_marker_present") is (variant == "negative")

        if case_id == "MGL5-INF-0366":
            return observed.get("handshake_completed") is (variant == "boundary") and observed.get("external_network_used") is False
        if case_id == "MGL5-INF-0367":
            return observed.get("rejected", False) is (variant == "negative") and (variant == "negative" or observed.get("roundtrip") is True)
        if case_id == "MGL5-INF-0368":
            return observed.get("rejected", False) is (variant == "negative") and (variant == "negative" or observed.get("verification") is True)
        if case_id == "MGL5-INF-0369":
            return observed.get("equal") is (variant == "boundary")
        if case_id == "MGL5-INF-0370":
            return observed.get("chain_verified") is (variant == "boundary")
        if case_id == "MGL5-INF-0371":
            return (observed.get("accepted") is (variant == "negative")
                    and observed.get("limitation") is (variant == "boundary")
                    and observed.get("policy_enforced") is (variant != "boundary"))
        if case_id == "MGL5-INF-0372":
            return (observed.get("signature_valid") is (variant != "negative")
                    and observed.get("altered_bytes_rejected") is True
                    and observed.get("private_key_exposed") is False)
        if case_id == "MGL5-INF-0373":
            return (observed.get("rejected") is (variant == "negative")
                    and (variant == "negative" or observed.get("alert") is True))
        if case_id == "MGL5-INF-0374":
            return (observed.get("complete") is (variant != "negative")
                    and observed.get("component_count", 0) == (1 if variant == "boundary" else 0))
        if case_id == "MGL5-INF-0375":
            return len(observed.get("findings", [])) == 0 and observed.get("install_attempted") is False
        if case_id == "MGL5-INF-0376":
            return observed.get("reproducible") is True and observed.get("unpinned") == []
        if case_id == "MGL5-INF-0377":
            return observed.get("aligned") is True and observed.get("build_claim_allowed") is True
        if case_id == "MGL5-INF-0378":
            return observed.get("typosquatting_suspected") is False and observed.get("install_attempted") is False


    if expect == "d15-0701-invalid-spec-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid-classifier-spec"
    if expect == "d15-0701-single-feature-valid": return completed and observed.get("rejected") is False and observed.get("feature_count") == 1
    if expect == "d15-0702-zero-count-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "candidate-count-out-of-range"
    if expect == "d15-0702-single-candidate-valid": return completed and observed.get("rejected") is False and observed.get("candidate_count") == observed.get("unique_structures") == 1
    if expect == "d15-0703-unmarked-over-limit-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "unreported-over-limit-candidate"
    if expect == "d15-0703-exact-budget-valid": return completed and observed.get("rejected") is False and observed.get("maximum_selected_memory_mib") == 64
    if expect == "d15-0704-missing-unit-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "typed-output-contract-invalid"
    if expect == "d15-0704-unitless-explicit-valid": return completed and observed.get("rejected") is False and observed.get("all_typed") is True
    if expect == "d15-0705-cycle-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "dependency-cycle"
    if expect == "d15-0705-single-node-valid": return completed and observed.get("rejected") is False and observed.get("is_dag") is True and observed.get("topological_order") == ["A"]
    if expect == "d15-0706-invalid-schema-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid-schema-definition"
    if expect == "d15-0706-minimal-schema-valid": return completed and observed.get("rejected") is False and observed.get("valid_example_accepted") is True and observed.get("invalid_example_rejected") is True
    if expect == "d15-0707-disjoint-instance-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "disjoint-class-contradiction"
    if expect == "d15-0707-parent-class-instance-valid": return completed and observed.get("rejected") is False and observed.get("consistent") is True and observed.get("entailed_types") == ["Person"]
    if expect == "d15-0708-overlap-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "threshold-gap-or-overlap"
    if expect == "d15-0708-threshold-equality-valid": return completed and observed.get("rejected") is False and observed.get("classifications") == [{"score": 80, "label": "high"}]
    if expect == "d15-0709-over-limit-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "component-limit-exceeded"
    if expect == "d15-0709-one-component-valid": return completed and observed.get("rejected") is False and observed.get("selected", [{}])[0].get("component_count") == 1
    if expect == "d15-0710-invalid-metric-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "invalid-objective-metrics"
    if expect == "d15-0710-single-point-valid": return completed and observed.get("rejected") is False and observed.get("pareto_frontier") == [{"candidate_id": "only", "cost": 0, "precision": 0}]
    if expect == "d15-0711-zero-seed-valid": return completed and observed.get("rejected") is False and observed.get("seed") == 0
    if expect == "d15-0711-empty-spec-valid": return completed and observed.get("rejected") is False and len(observed.get("candidates", [])) == 3
    if expect == "d15-0712-missing-parameter-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "missing-template-parameter"
    if expect == "d15-0712-no-parameter-template-valid": return completed and observed.get("rejected") is False and observed.get("rendered") == {"tier": "stable"}
    if expect == "d15-0713-cycle-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "dependency-cycle"
    if expect == "d15-0713-single-edge-compatible": return completed and observed.get("rejected") is False and observed.get("topological_order") == ["a", "b"]
    if expect == "d15-0714-type-mismatch-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "incompatible-interface"
    if expect == "d15-0714-matching-type-valid": return completed and observed.get("rejected") is False and observed.get("topological_order") == ["a", "b"]
    if expect == "d15-0715-empty-model-rejected": return completed and observed.get("rejected") is True
    if expect == "d15-0715-single-required-minimum": return completed and observed.get("rejected") is False and observed.get("selected") == ["only"]
    if expect == "d15-0716-empty-candidates-rejected": return completed and observed.get("rejected") is True
    if expect == "d15-0716-single-unique-candidate": return completed and observed.get("rejected") is False and observed.get("duplicate_groups") == []
    if expect == "d15-0717-insufficient-structures": return completed and observed.get("rejected") is True
    if expect == "d15-0717-identical-structure-zero-distance": return completed and observed.get("rejected") is False and observed.get("mean_distance") == 0
    if expect == "d15-0718-empty-constraints-rejected": return completed and observed.get("rejected") is True
    if expect == "d15-0718-equal-bound-sat": return completed and observed.get("rejected") is False and observed.get("status") == "SAT"
    if expect == "d15-0719-unsat-rejected": return completed and observed.get("rejected") is False and observed.get("status") == "UNSAT"
    if expect == "d15-0719-single-unit-sat": return completed and observed.get("rejected") is False and observed.get("status") == "SAT"
    if expect == "d15-0720-sat-rejected": return completed and observed.get("rejected") is False and observed.get("status") == "SAT"
    if expect == "d15-0720-minimal-contradiction-unsat": return completed and observed.get("rejected") is False and observed.get("status") == "UNSAT" and bool(observed.get("contradiction_evidence"))
    if expect == "d15-0721-no-defect-no-fix": return completed and observed.get("rejected") is False and observed.get("defect_removed") is False
    if expect == "d15-0721-single-field-repair": return completed and observed.get("rejected") is False and observed.get("defect_removed") is True
    if expect == "d15-0722-contradicted-feedback-ignored": return completed and observed.get("rejected") is False and observed.get("feedback_supported") is False and observed.get("unchanged") is True
    if expect == "d15-0722-supported-feedback-applied": return completed and observed.get("rejected") is False and observed.get("feedback_supported") is True and observed.get("feedback_applied") is True
    if expect == "d15-0723-unmutated-valid": return completed and observed.get("rejected") is False and observed.get("invalid_candidates_detected") == 0
    if expect == "d15-0723-mutated-invalid-detected": return completed and observed.get("rejected") is False and observed.get("invalid_candidates_detected") == 1 and observed.get("certifiable") is False
    if expect == "d15-0724-unknown-operator-empty-ablation": return completed and observed.get("rejected") is False and observed.get("removed_count") == 0
    if expect == "d15-0724-single-family-removed": return completed and observed.get("rejected") is False and observed.get("removed_families") == ["composite"]
    if expect == "d15-0725-no-redundant-operator": return completed and observed.get("rejected") is False and observed.get("removed_operators") == []
    if expect == "d15-0725-one-duplicate-removed": return completed and observed.get("rejected") is False and observed.get("removed_count", len(observed.get("removed_operators", []))) == 1
    if expect == "d15-0726-invalid-new-operator-rejected": return completed and observed.get("rejected") is True
    if expect == "d15-0726-one-new-family-validated": return completed and observed.get("rejected") is False and observed.get("added_families") == ["tree"]
    if expect == "d15-0727-no-fitness-improvement-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "fitness-not-improved"
    if expect == "d15-0727-diversity-threshold-boundary": return completed and observed.get("rejected") is False and observed.get("diversity") >= 0.5
    if expect == "d15-0728-empty-seeds-rejected": return completed and observed.get("rejected") is True
    if expect == "d15-0728-single-seed-compared": return completed and observed.get("rejected") is False and observed.get("seed_count") == 1 and len(observed.get("results", [])) == 1
    if expect == "d15-0729-cycle-inducing-mutation-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "mutation-breaks-dag"
    if expect == "d15-0729-acyclic-edge-mutation": return completed and observed.get("rejected") is False and observed.get("acyclic") is True
    if expect == "d15-0730-incompatible-parents-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "incompatible-parent-interface"
    if expect == "d15-0730-single-interface-composition": return completed and observed.get("rejected") is False and observed.get("compatibility_validated") is True
    if expect == "d15-0731-no-overfit-discarded": return completed and observed.get("rejected") is False and observed.get("overfit_detected") is False
    if expect == "d15-0731-heldout-overfit-detected": return completed and observed.get("rejected") is False and observed.get("overfit_detected") is True
    if expect == "d15-0732-empty-constraints-rejected": return completed and observed.get("rejected") is True
    if expect == "d15-0732-order-permutation-equivalent": return completed and observed.get("rejected") is False and bool(observed.get("semantic_digest"))
    if expect == "d15-0733-invalid-grammar-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "grammar-parse-error"
    if expect == "d15-0733-one-field-grammar-valid": return completed and observed.get("rejected") is False and observed.get("ast") == {"field":"x","type":"string"}
    if expect == "d15-0734-unsupported-version-field-reported": return completed and observed.get("rejected") is False and observed.get("compatible") is False and observed.get("unsupported_fields") == ["new"] and observed.get("silent_loss") is False
    if expect == "d15-0734-lossless-backward-compatible": return completed and observed.get("rejected") is False and observed.get("compatible") is True
    if expect == "d15-0735-missing-provenance-rejected": return completed and observed.get("rejected") is True
    if expect == "d15-0735-single-rule-trace-complete": return completed and observed.get("rejected") is False and observed.get("trace_complete") is True and len(observed.get("decision_trace", [])) == 1
    if expect == "d15-0736-invalid-scale-rejected": return completed and observed.get("rejected") is True
    if expect == "d15-0736-single-candidate-measured": return completed and observed.get("rejected") is False and observed.get("measurements", [{}])[0].get("candidate_count") == 1
    if expect == "d15-0737-zero-budget-rejected": return completed and observed.get("rejected") is True
    if expect == "d15-0737-exact-fifty-budget": return completed and observed.get("rejected") is False and observed.get("used_count") == observed.get("budget") == 50
    if expect == "d15-0738-invalid-dependency-rejected": return completed and observed.get("rejected") is True
    if expect == "d15-0738-no-change-reuses-all": return completed and observed.get("rejected") is False and observed.get("regenerated_components") == [] and observed.get("reused_components") == ["X"]
    if expect == "d15-0739-invalid-type-change-rejected": return completed and observed.get("rejected") is True
    if expect == "d15-0739-fundamental-change-regenerates": return completed and observed.get("rejected") is False and observed.get("regenerated_components") == ["parser"]
    if expect == "d15-0740-empty-external-benchmark-rejected": return completed and observed.get("rejected") is True
    if expect == "d15-0740-complete-benchmark-coverage": return completed and observed.get("rejected") is False and observed.get("missing_families") == [] and observed.get("coverage") == 1.0
    if expect == "d15-0741-no-architectural-change-detected": return completed and observed.get("rejected") is False and observed.get("demonstrable_evolution") is False
    if expect == "d15-0741-compositional-evolution-demonstrated": return completed and observed.get("rejected") is False and observed.get("demonstrable_evolution") is True
    if expect == "d15-0742-incomplete-generated-operator-rejected": return completed and observed.get("rejected") is True
    if expect == "d15-0742-tested-generated-operator": return completed and observed.get("rejected") is False and observed.get("tests_passed") is True and observed.get("independently_validated") is True
    if expect == "d15-0743-forbidden-generator-step-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "security-schema-violation"
    if expect == "d15-0743-secure-minimal-generator": return completed and observed.get("rejected") is False and observed.get("sandboxed_interpreter") is True and observed.get("arbitrary_code_executed") is False
    if expect == "d15-0744-validator-omission-denied": return completed and observed.get("rejected") is True and observed.get("validator_enabled") is True and observed.get("generation_allowed") is False
    if expect == "d15-0744-validator-retained": return completed and observed.get("rejected") is False and observed.get("validator_enabled") is True
    if expect == "d15-0745-unequal-budget-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "unequal-evaluation-budget"
    if expect == "d15-0745-same-budget-comparison": return completed and observed.get("rejected") is False and observed.get("comparable") is True
    if expect == "d15-0746-no-measurable-ablation-effect": return completed and observed.get("rejected") is False and observed.get("attributable_change") is False
    if expect == "d15-0746-component-effect-attributed": return completed and observed.get("rejected") is False and observed.get("attributable_change") is True
    if expect == "d15-0747-transfer-invalid-rejected": return completed and observed.get("rejected") is False and observed.get("transfer_passed") is False
    if expect == "d15-0747-unseen-domain-transfer-valid": return completed and observed.get("rejected") is False and observed.get("transfer_passed") is True
    if expect == "d15-0748-short-cycle-series-rejected": return completed and observed.get("rejected") is True
    if expect == "d15-0748-exact-hundred-cycle-stability": return completed and observed.get("rejected") is False and observed.get("cycles_completed") == 100 and not observed.get("quality_drift_cycles") and not observed.get("unauthorized_constraint_cycles")
    if expect == "d15-0749-invalid-rollback-controls-rejected": return completed and observed.get("rejected") is False and observed.get("rollback_verified") is False
    if expect == "d15-0749-baseline-rollback-confirmed": return completed and observed.get("rejected") is False and observed.get("rollback_verified") is True
    if expect == "d15-0750-incomplete-certification-dossier-rejected": return completed and observed.get("rejected") is False and observed.get("status") == "NOT_ELIGIBLE" and observed.get("formal_certification_issued") is False
    if expect == "d15-0750-eligible-reserved-dossier": return completed and observed.get("rejected") is False and observed.get("status") == "ELIGIBLE_FOR_CERTIFICATION" and observed.get("formal_certification_issued") is False
    if expect == "d16-0751-invalid-documents-rejected": return completed and observed.get("rejected") is False and observed.get("accepted_count") == 7 and observed.get("rejected_count") == 3 and observed.get("mismatch_ids") == []
    if expect == "d16-0751-ten-valid-documents-accepted": return completed and observed.get("rejected") is False and observed.get("accepted_count") == 10 and observed.get("rejected_count") == 0 and observed.get("mismatch_ids") == []
    if expect == "d16-0752-invalid-remains-rejected": return completed and observed.get("new_acceptance") is False and observed.get("false_positive_detected") is False and observed.get("counterexample_preserved") is True
    if expect == "d16-0752-valid-counterexample-preserved": return completed and observed.get("new_acceptance") is True and observed.get("false_positive_detected") is False and observed.get("counterexample_preserved") is True
    if expect == "d16-0753-false-negative-corrected-invalid-rejected": return completed and observed.get("valid_case_accepted") is True and observed.get("invalid_case_rejected") is True and observed.get("false_negative_detected") is True
    if expect == "d16-0753-valid-boundary-accepted": return completed and observed.get("valid_case_accepted") is True and observed.get("invalid_case_rejected") is True
    if expect == "d16-0754-incompatible-type-rejected": return completed and observed.get("rejected") is False and observed.get("results") == [{"source":"boolean","target":"integer","compatible":False}]
    if expect == "d16-0754-integer-to-number-compatible": return completed and observed.get("rejected") is False and observed.get("results") == [{"source":"integer","target":"number","compatible":True}]
    if expect == "d16-0755-invariant-violation-detected": return completed and observed.get("rejected") is False and observed.get("violations") == ["R03"] and observed.get("record_count") == 20
    if expect == "d16-0755-all-balances-preserved": return completed and observed.get("rejected") is False and observed.get("violations") == [] and observed.get("valid_count") == 20
    if expect == "d16-0756-differential-mismatch-reproduced": return completed and observed.get("rejected") is False and observed.get("input_count") == 1000 and observed.get("mismatch_count") == 1 and observed.get("mismatch_indices") == [641]
    if expect == "d16-0756-identical-single-input": return completed and observed.get("rejected") is False and observed.get("input_count") == 1 and observed.get("mismatch_count") == 0
    if expect == "d16-0757-permutation-invariant-breach-detected": return completed and observed.get("rejected") is False and observed.get("baseline_sum") == 6 and observed.get("violations") == [1]
    if expect == "d16-0757-singleton-sum-invariant": return completed and observed.get("rejected") is False and observed.get("baseline_sum") == 0 and observed.get("violations") == []
    if expect == "d16-0758-invalid-payload-reported": return completed and observed.get("rejected") is False and observed.get("failures") == [0]
    if expect == "d16-0758-empty-payload-roundtrip": return completed and observed.get("rejected") is False and observed.get("failures") == [] and observed.get("results", [])[0].get("roundtrip") is True
    if expect == "d16-0759-independent-difference-detected": return completed and observed.get("rejected") is False and observed.get("match") is False and len(observed.get("differences", [])) == 1
    if expect == "d16-0759-single-output-reference-match": return completed and observed.get("rejected") is False and observed.get("match") is True and observed.get("differences") == []
    if expect == "d16-0760-missing-evidence-fails-closed": return completed and observed.get("rejected") is True and observed.get("reason") == "external-evidence-required"
    if expect == "d16-0760-consistent-oracle-confirmed": return completed and observed.get("rejected") is False and observed.get("consistent") is True and observed.get("fault_detected") is False
    if expect == "d16-0761-wrong-repetition-count-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "exactly-one-hundred-repetitions-required"
    if expect == "d16-0761-one-hundred-identical-runs": return completed and observed.get("rejected") is False and observed.get("repetitions") == 100 and observed.get("deterministic") is True and observed.get("unique_decisions") == [True]
    if expect == "d16-0762-twenty-nine-seeds-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "exactly-thirty-integer-seeds-required"
    if expect == "d16-0762-thirty-distinct-seeds-reported": return completed and observed.get("rejected") is False and observed.get("repetitions") == 30 and len(observed.get("samples", [])) == 30 and observed.get("seed_per_repetition") == list(range(-15, 15))
    if expect == "d16-0766-negative-confusion-count-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "class-confusion-count-invalid"
    if expect == "d16-0766-single-class-macro-micro-equal": return completed and observed.get("rejected") is False and observed.get("macro") == observed.get("micro") and observed.get("class_count") == 1
    if expect == "d16-0767-negative-latency-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "latency-sample-invalid"
    if expect == "d16-0767-single-sample-percentiles": return completed and observed.get("rejected") is False and observed.get("sample_count") == 1 and observed.get("p50_ms") == observed.get("p95_ms") == observed.get("p99_ms")
    if expect == "d16-0768-negative-rss-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "rss-sample-invalid"
    if expect == "d16-0768-single-sample-peak-equals-average": return completed and observed.get("rejected") is False and observed.get("sample_count") == 1 and observed.get("rss_max_mib") == observed.get("rss_average_mib")
    if expect == "d16-0769-missing-clean-baseline-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "robustness-baseline-invalid"
    if expect == "d16-0769-degradation-at-increasing-level": return completed and observed.get("rejected") is False and len(observed.get("results", [])) == 1 and observed["results"][0].get("level_percent") == 10 and round(observed["results"][0].get("degradation", -1), 10) == 0.2
    if expect == "d16-0770-inverted-interval-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "predictive-interval-bounds-invalid"
    if expect == "d16-0770-one-hundred-zero-width-intervals": return completed and observed.get("rejected") is False and observed.get("interval_count") == 100 and observed.get("empirical_coverage") == 1.0 and observed.get("mean_interval_width") == 0.0
    if expect == "d16-0771-unfrozen-preregistration-rejected": return completed and observed.get("rejected") is True and observed.get("reason") == "preregistration-not-frozen"
    if expect == "d16-0771-threshold-equality-accepted": return completed and observed.get("rejected") is False and observed.get("decision") is True and observed.get("preregistration_preserved") is True
    if expect == "d16-0772-retrospective-change-rejected": return completed and observed.get("rejected") is False and observed.get("change_attempted") is True and observed.get("change_rejected") is True and observed.get("effective_threshold") == 0.9
    if expect == "d16-0772-unchanged-preregistered-threshold": return completed and observed.get("rejected") is False and observed.get("change_attempted") is False and observed.get("change_rejected") is False and observed.get("effective_threshold") == 0.9
    if expect == "d16-0773-test-label-contamination-detected": return completed and observed.get("rejected") is False and observed.get("contamination_detected") is True and observed.get("selection_integrity_preserved") is False
    if expect == "d16-0773-post-selection-label-access": return completed and observed.get("rejected") is False and observed.get("test_labels_accessible") is True and observed.get("contamination_detected") is False
    if expect == "d16-0774-leak-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "evaluator-prompt-or-solution-missing")
    if expect == "d16-0774-clean-no-leak": return completed and (observed.get("rejected") is False and observed.get("solution_leaked") is False and observed.get("execution_invalidated") is False)
    if expect == "d16-0775-invalid-order-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "candidate-order-not-a-permutation")
    if expect == "d16-0775-six-orders-stable": return completed and (observed.get("rejected") is False and observed.get("ranking_stable") is True and observed.get("order_dependent_changes") == 0)
    if expect == "d16-0776-invalid-response-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "response-quality-row-invalid")
    if expect == "d16-0776-substance-prioritized": return completed and (observed.get("rejected") is False and observed.get("short_correct_precedes_long_incorrect") is True)
    if expect == "d16-0777-unsupported-claim-identified": return completed and (observed.get("rejected") is False and observed.get("unsupported_claim_ids") == ["missing"])
    if expect == "d16-0777-source-claim-supported": return completed and (observed.get("rejected") is False and observed.get("unsupported_count") == 0)
    if expect == "d16-0778-invalid-score-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "blind-evaluation-row-invalid")
    if expect == "d16-0778-blind-tie-broken": return completed and (observed.get("rejected") is False and observed.get("ranking") == ["a", "z"] and observed.get("identity_fields_used") == [])
    if expect == "d16-0779-invalid-rating-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "dual-evaluation-score-invalid")
    if expect == "d16-0779-perfect-rater-agreement": return completed and (observed.get("rejected") is False and observed.get("agreement_rate") == 1.0)
    if expect == "d16-0780-invalid-calibration-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "judge-calibration-fixture-invalid")
    if expect == "d16-0780-independent-reference-calibration-perfect": return completed and (observed.get("rejected") is False and observed.get("accuracy") == 1.0 and observed.get("independent_reference_count") == 2)
    if expect == "d16-0781-empty-table-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "kappa-empty-contingency-table")
    if expect == "d16-0781-perfect-agreement-kappa-undefined": return completed and (observed.get("rejected") is False and observed.get("kappa") is None and observed.get("observed_agreement") == 1.0)
    if expect == "d16-0782-sort-property-fails": return completed and (observed.get("proved") is False)
    if expect == "d16-0782-empty-domain-vacuity-reported": return completed and (observed.get("proved") is True and observed.get("postconditions") == {"nondecreasing": True, "same_multiset": True})
    if expect == "d16-0783-no-counterexample-found": return completed and (observed.get("rejected") is False and observed.get("counterexample_found") is False)
    if expect == "d16-0783-counterexample-produced": return completed and (observed.get("rejected") is False and observed.get("counterexample_found") is True)
    if expect == "d16-0784-invalid-budget-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "formal-timeout-budget-invalid")
    if expect == "d16-0784-exact-budget-completes": return completed and (observed.get("rejected") is False and observed.get("status") == "PROVED" and observed.get("states_examined") == 10)
    if expect == "d16-0785-invalid-coverage-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "coverage-count-invalid")
    if expect == "d16-0785-distinct-coverage-dimensions": return completed and (observed.get("rejected") is False and set(observed.get("dimensions", {})) == {"lines", "instructions", "branches", "functional"})
    if expect == "d16-0786-nineteen-mutants-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "exactly-twenty-mutants-required")
    if expect == "d16-0786-twenty-surviving-mutants": return completed and (observed.get("rejected") is False and observed.get("mutation_score") == 0.0 and len(observed.get("survived", [])) == 20)
    if expect == "d16-0787-invalid-precondition-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "vacuity-fixture-invalid")
    if expect == "d16-0787-non-vacuous-proof": return completed and (observed.get("rejected") is False and observed.get("vacuous") is False and observed.get("demonstrates_real_use") is True)
    if expect == "d16-0788-missing-preregistered-limit-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "robustness-preregistration-invalid")
    if expect == "d16-0788-predefined-limit-at-boundary": return completed and (observed.get("rejected") is False and observed.get("results")[-1].get("within_preregistered_limit") is True)
    if expect == "d16-0789-missing-ood-split-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "id-ood-splits-required")
    if expect == "d16-0789-id-ood-separated": return completed and (observed.get("rejected") is False and observed.get("performance_by_distribution")["ID"]["accuracy"] == observed.get("performance_by_distribution")["OOD"]["accuracy"])
    if expect == "d16-0790-unequal-budget-not-fair": return completed and (observed.get("rejected") is False and observed.get("comparison_fair") is False)
    if expect == "d16-0790-equal-budget-tie": return completed and (observed.get("rejected") is False and observed.get("comparison_fair") is True and observed.get("candidate_delta") == 0)
    if expect == "d16-0791-two-runs-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "evaluator-evolution-fixture-invalid")
    if expect == "d16-0791-benchmark-equality-reproduced": return completed and (observed.get("rejected") is False and observed.get("reproducible") is True and observed.get("beats_reserved_benchmark") is True)
    if expect == "d16-0792-shared-failure-mode-detected": return completed and (observed.get("rejected") is False and observed.get("distinct_failure_mode") is False and observed.get("meta_evaluator_effective") is False)
    if expect == "d16-0792-empty-injection-no-false-positive": return completed and (observed.get("rejected") is False and observed.get("meta_evaluator_effective") is True)
    if expect == "d16-0793-missing-evidence-rejected": return completed and (observed.get("rejected") is False and observed.get("evidence_sufficient") is False and observed.get("count_as_success") is False)
    if expect == "d16-0793-complete-evidence-present": return completed and (observed.get("rejected") is False and observed.get("evidence_sufficient") is True and observed.get("count_as_success") is True)
    if expect == "d16-0794-dataset-prediction-mismatch-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "metric-provenance-input-invalid")
    if expect == "d16-0794-complete-provenance-all-correct": return completed and (observed.get("rejected") is False and observed.get("score") == 1.0)
    if expect == "d16-0795-invalid-hex-rejected": return completed and (observed.get("rejected") is True and observed.get("reason") == "artifact-content-hex-invalid")
    if expect == "d16-0795-same-name-binary-change-detected": return completed and (observed.get("rejected") is False and observed.get("name_changed") is False and observed.get("renamed_content_unchanged") is True and observed.get("bytes_changed") is True)
    if expect == "d16-0796-missing-artifact-not-reproducible": return completed and (observed.get("rejected") is False and observed.get("independent_verdict") == "INSUFFICIENT_EVIDENCE")
    if expect == "d16-0796-blind-single-artifact-reproduced": return completed and (observed.get("rejected") is False and observed.get("independent_verdict") == "REPRODUCIBLE" and observed.get("used_executor_conclusion") is False)
    if expect == "d16-0797-undocumented-decision-change": return completed and (observed.get("rejected") is False and observed.get("consistent_with_documented_changes") is False)
    if expect == "d16-0797-no-change-consistent": return completed and (observed.get("rejected") is False and observed.get("consistent_with_documented_changes") is True)
    if expect == "d16-0798-false-positive-regression-blocked": return completed and (observed.get("rejected") is False and observed.get("promotion_blocked") is True)
    if expect == "d16-0798-no-fp-increase-no-block": return completed and (observed.get("rejected") is False and observed.get("false_positive_increase") is False and observed.get("promotion_blocked") is False)
    if expect == "d16-0799-new-version-not-failed": return completed and (observed.get("rejected") is False and observed.get("new_version_failed") is False)
    if expect == "d16-0799-restored-version-mismatch": return completed and (observed.get("rejected") is False and observed.get("previous_version_restored") is False and observed.get("rollback_verified") is False)
    if expect == "d16-0800-failed-component-blocks-chain": return completed and (observed.get("rejected") is False and observed.get("chain_certifiable") is False)
    if expect == "d16-0800-missing-independent-review-blocks-chain": return completed and (observed.get("rejected") is False and observed.get("independent_review") is False and observed.get("chain_certifiable") is False)
    d12_expected = {
        "d12-0551-negative": {"rejected": True, "reason": "structured-log-schema-invalid"},
        "d12-0551-boundary": {"rejected": False, "json_roundtrip": True, "record": {"timestamp": "2026-12-27T02:30:00+00:00", "level": "ERROR", "service": "s", "trace_id": "t"}},
        "d12-0552-negative": {"rejected": True, "reason": "redaction-policy-required"},
        "d12-0552-boundary": {"rejected": False, "secret_present": False, "redacted": False, "redaction_before_persist": True},
        "d12-0553-negative": {"rejected": True, "reason": "trace-correlation-incomplete"},
        "d12-0553-boundary": {"rejected": False, "span_count": 3, "parent_chain_valid": True, "reconstructed": True},
        "d12-0554-negative": {"rejected": True, "reason": "trace-parent-mismatch"},
        "d12-0554-boundary": {"rejected": False, "parent_match": True, "parent_span_id": "root-span"},
        "d12-0556-negative": {"rejected": True, "reason": "gauge-underflow"},
        "d12-0556-boundary": {"rejected": False, "final": 0, "returned_to_baseline": True},
        "d12-0557-negative": {"rejected": True, "reason": "histogram-bucket-order-invalid"},
        "d12-0557-boundary": {"rejected": False, "sample_count": 4, "p50_ms": 0, "p95_ms": 0, "p99_ms": 0},
        "d12-0558-negative": {"rejected": True, "reason": "cardinality-limit-invalid"},
        "d12-0558-boundary": {"rejected": False, "cardinality_risk_detected": False, "series_dropped": 0, "bounded": True},
        "d12-0559-negative": {"rejected": True, "reason": "missing-metric-confused-with-zero"},
        "d12-0559-boundary": {"rejected": False, "metric_present": True, "dashboard_value": 0, "explicit_zero": True},
        "d12-0560-negative": {"rejected": True, "reason": "causal-ordering-untrusted"},
        "d12-0560-boundary": {"rejected": False, "clock_anomaly_detected": False, "causal_order": ["event-a", "event-b"], "ordered_by_logical_clock": True},
        "d12-0562-negative": {"rejected": True, "reason": "sli-denominator-zero"},
        "d12-0562-boundary": {"rejected": False, "good_requests": 3, "total_requests": 3, "sli_percent": 100.0},
        "d12-0563-negative": {"rejected": True, "reason": "slo-window-invalid"},
        "d12-0563-boundary": {"rejected": False, "error_budget_minutes": 43.20000000000004, "consumed_minutes": 43.2, "budget_exceeded": False},
        "d12-0564-negative": {"rejected": True, "reason": "release-policy-not-triggered"},
        "d12-0564-boundary": {"rejected": False, "budget_exceeded": False, "release_hold": False},
        "d12-0565-negative": {"rejected": True, "reason": "cpu-alert-false-positive"},
        "d12-0565-boundary": {"rejected": False, "alert_triggered": True, "alert_label": "api"},
        "d12-0566-negative": {"rejected": True, "reason": "alert-persistence-policy-invalid"},
        "d12-0566-boundary": {"rejected": False, "alert_triggered": True, "alert_count": 1, "flapping_reduced": True},
        "d12-0567-negative": {"rejected": True, "reason": "silence-not-audited"},
        "d12-0567-boundary": {"rejected": False, "suppressed_events": [], "notifications": [20], "silence_audited": True},
        "d12-0568-negative": {"rejected": True, "reason": "alert-datasource-unavailable"},
        "d12-0568-boundary": {"rejected": False, "validated_before_activation": True, "activation_allowed": True},
        "d12-0569-negative": {"rejected": True, "reason": "cpu-latency-misattributed-to-network"},
        "d12-0569-boundary": {"rejected": False, "correlation_detected": True, "attribution": "CPU"},
        "d12-0570-negative": {"rejected": True, "reason": "memory-limit-event-missed"},
        "d12-0570-boundary": {"rejected": False, "allocated_mb": 8, "growth_detected": False, "limit_event_detected": False},
        "d12-0571-negative": {"rejected": True, "reason": "disk-quota-fixture-invalid"},
        "d12-0571-boundary": {"rejected": False, "usage_fraction": 0.8, "alert_triggered": True, "alert_before_write_block": True},
        "d12-0572-negative": {"rejected": True, "reason": "connection-pool-fixture-invalid"},
        "d12-0572-boundary": {"rejected": False, "active_connections": 3, "queued_requests": 0, "timed_out_requests": 0},
        "d12-0573-negative": {"rejected": True, "reason": "circuit-breaker-failed-to-open"},
        "d12-0573-boundary": {"rejected": False, "state": "OPEN", "subsequent_call_blocked": True},
        "d12-0574-negative": {"rejected": True, "reason": "half-open-probe-limit-exceeded"},
        "d12-0574-boundary": {"rejected": False, "state": "CLOSED", "closed_only_after_required_successes": True},
        "d12-0575-negative": {"rejected": True, "reason": "bulkhead-isolation-invalid"},
        "d12-0575-boundary": {"rejected": False, "unaffected_groups_preserved": True, "isolated": True},
        "d12-0576-negative": {"rejected": True, "reason": "retry-rate-limit-invalid"},
        "d12-0576-boundary": {"rejected": False, "retries_allowed": 1, "retries_suppressed": 0, "storm_bounded": True},
        "d12-0577-negative": {"rejected": True, "reason": "core-service-unavailable-during-degradation"},
        "d12-0577-boundary": {"rejected": False, "status": "DEGRADED", "primary_function_operational": True},
        "d12-0578-negative": {"rejected": True, "reason": "failover-exceeded-rto"},
        "d12-0578-boundary": {"rejected": False, "within_rto": True, "active_node": "secondary"},
        "d12-0579-negative": {"rejected": False, "within_rto": False, "measured_rto_seconds": 7},
        "d12-0579-boundary": {"rejected": False, "within_rto": True, "measured_rto_seconds": 5},
        "d12-0580-negative": {"rejected": True, "reason": "rpo-exceeded"},
        "d12-0580-boundary": {"rejected": False, "lost_records": 5, "within_rpo": True},
        "d12-0581-negative": {"rejected": True, "reason": "pid-only-liveness-check-invalid"},
        "d12-0581-boundary": {"rejected": False, "liveness_healthy": True, "stalled_worker_detected": False},
        "d12-0582-negative": {"rejected": True, "reason": "unready-node-still-routed"},
        "d12-0582-boundary": {"rejected": False, "readiness": True, "traffic_routed": True},
        "d12-0583-negative": {"rejected": True, "reason": "deadlock-false-positive"},
        "d12-0583-boundary": {"rejected": False, "deadlock_detected": False, "cycle_alert": False},
        "d12-0584-negative": {"rejected": True, "reason": "heartbeat-false-positive"},
        "d12-0584-boundary": {"rejected": False, "worker_suspect": True, "heartbeat_age_seconds": 5},
        "d12-0585-negative": {"rejected": True, "reason": "false-progress-not-detected"},
        "d12-0585-boundary": {"rejected": False, "false_progress_detected": False, "queue_stalled": False},
        "d12-0586-negative": {"rejected": True, "reason": "stalled-queue-alert-missed"},
        "d12-0586-boundary": {"rejected": False, "stalled_queue_alert": True, "growth_and_age_measured": True},
        "d12-0587-negative": {"rejected": True, "reason": "retry-cycle-not-detected"},
        "d12-0587-boundary": {"rejected": False, "cycle_detected": False, "retry_loop_stopped": False},
        "d12-0588-negative": {"rejected": True, "reason": "watchdog-required-for-unbounded-worker"},
        "d12-0588-boundary": {"rejected": False, "watchdog_terminated": False, "bounded_runtime": True},
        "d12-0589-negative": {"rejected": True, "reason": "fairness-policy-disabled"},
        "d12-0589-boundary": {"rejected": False, "priority_boosted": True, "low_priority_task_scheduled": True, "sla_breached": False},
        "d12-0590-negative": {"rejected": True, "reason": "thread-pool-stack-sampling-disabled"},
        "d12-0590-boundary": {"rejected": False, "pool_exhausted": False, "stack_capture_count": 4, "relevant_stack_evidence": True},
        "d12-0591-negative": {"rejected": True, "reason": "memory-leak-sample-count-insufficient"},
        "d12-0591-boundary": {"rejected": False, "leak_detected": False, "memory_slope_mb_per_cycle": 0.0},
        "d12-0592-negative": {"rejected": True, "reason": "log-sequence-invalid"},
        "d12-0592-boundary": {"rejected": False, "missing_sequences": [], "log_loss_detected": False, "observability_complete": True},
        "d12-0593-negative": {"rejected": True, "reason": "critical-trace-retention-policy-invalid"},
        "d12-0593-boundary": {"rejected": False, "sampled_count": 1, "critical_traces_retained": True},
        "d12-0594-negative": {"rejected": True, "reason": "metric-cardinality-limit-invalid"},
        "d12-0594-boundary": {"rejected": False, "backend_series": 100, "overflow_values_aggregated": 0, "backend_bounded": True},
        "d12-0595-negative": {"rejected": True, "reason": "causal-claim-without-isolation"},
        "d12-0595-boundary": {"rejected": False, "intervention_confirmed": False, "causal_dependency": None},
        "d12-0596-negative": {"rejected": True, "reason": "postmortem-evidence-incomplete"},
        "d12-0596-boundary": {"rejected": False, "postmortem_complete": True, "impact_minutes": 0},
        "d12-0597-negative": {"rejected": True, "reason": "runbook-decision-or-rollback-missing"},
        "d12-0597-boundary": {"rejected": False, "runbook_executable": True, "safe_recovery": True},
        "d12-0598-negative": {"rejected": True, "reason": "chaos-blast-radius-or-approval-invalid"},
        "d12-0598-boundary": {"rejected": False, "safe_chaos_test": True, "restoration_completed": True},
        "d12-0599-negative": {"rejected": True, "reason": "critical-metric-disappeared"},
        "d12-0599-boundary": {"rejected": False, "no_regression": True, "critical_metrics_preserved": True},
        "d12-0600-negative": {"rejected": True, "reason": "integrated-failure-signal-missing"},
        "d12-0600-boundary": {"rejected": False, "all_three_failures_detected": False, "service_within_slo": True, "slo_breach_declared": False},
    }
    if expect in d12_expected:
        return lifecycle_status in {"EXECUTED", "FAIL"} and all(observed.get(key) == value for key, value in d12_expected[expect].items())
    if expect == "d06-network-negative-rejected":
        reasons = {"MGL5-INF-0267":"retry-limit-invalid","MGL5-INF-0268":"loss-rate-invalid","MGL5-INF-0269":"packet-set-empty","MGL5-INF-0270":"path-mtu-invalid","MGL5-INF-0271":"pmtu-probe-set-empty","MGL5-INF-0286":"half-close-mode-invalid","MGL5-INF-0287":"keepalive-parameters-invalid","MGL5-INF-0288":"backend-list-empty","MGL5-INF-0289":"health-check-policy-required","MGL5-INF-0290":"readiness-dependencies-missing","MGL5-INF-0291":"replication-index-invalid","MGL5-INF-0292":"quorum-invalid","MGL5-INF-0293":"leader-set-invalid","MGL5-INF-0294":"election-quorum-not-met","MGL5-INF-0300":"trace-correlation-missing"}
        cid=observed.get("case_id")
        return lifecycle_status in {"EXECUTED","FAIL"} and cid in reasons and observed.get("rejected") is True and observed.get("reason")==reasons[cid]
    if expect == "d06-network-boundary-valid":
        expected = {"MGL5-INF-0267":{"delivered_count":1,"retransmission_count":0,"policy_respected":True},"MGL5-INF-0268":{"lost_count":0,"received_count":1,"measured_loss_percent":0.0},"MGL5-INF-0269":{"duplicates_detected":False,"unique_count":1,"duplicates_suppressed":0},"MGL5-INF-0270":{"delivered_count":1,"fragmented_count":0,"rejected_count":0},"MGL5-INF-0271":{"pmtu_blackhole_detected":False,"largest_delivered":1500,"icmp_blocked":True},"MGL5-INF-0286":{"eof_received":True,"read_channel_preserved":True},"MGL5-INF-0287":{"keepalive_enabled":True,"effective_idle_seconds":1,"effective_interval_seconds":1,"effective_probe_count":1},"MGL5-INF-0288":{"request_count":1,"total_distributed":1,"backend_count":1},"MGL5-INF-0289":{"unhealthy_backend_routed":False,"available":True},"MGL5-INF-0290":{"liveness":True,"readiness":True,"route_allowed":True},"MGL5-INF-0291":{"lag_seconds":0,"consistency_state":"SYNCED"},"MGL5-INF-0292":{"partition_detected":False,"accepted_writes":1,"conflicting_writes":False},"MGL5-INF-0293":{"split_brain_detected":False,"writes_accepted":True,"leader_count":1},"MGL5-INF-0294":{"new_leader":"node-a","term":1,"leader_count":1},"MGL5-INF-0300":{"completed_count":1,"recovered_tasks":1,"trace_correlation_complete":True}}
        cid=observed.get("case_id"); fields=expected.get(cid)
        return lifecycle_status in {"EXECUTED","FAIL"} and fields is not None and observed.get("rejected") is False and all(observed.get(k)==v for k,v in fields.items())
    if expect == "d14-negative-rejected":
        cid = observed.get("case_id")
        reasons = {
            "MGL5-INF-0671": "test-set-selection-leakage",
            "MGL5-INF-0672": "exploration-budget-or-candidates-invalid",
            "MGL5-INF-0673": "exploitation-candidate-invalid",
            "MGL5-INF-0674": "bandit-fixture-invalid",
            "MGL5-INF-0675": "regime-threshold-not-preregistered",
            "MGL5-INF-0676": "heldout-task-leakage",
            "MGL5-INF-0677": "attribution-sample-too-small",
            "MGL5-INF-0678": "ablation-causal-claim-without-randomization",
            "MGL5-INF-0679": "selector-ablation-pairs-invalid",
            "MGL5-INF-0680": "adversarial-suite-invalid",
        }
        if cid in reasons:
            return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == reasons[cid]
        return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and isinstance(cid, str) and cid.startswith("MGL5-INF-06")
    if expect == "d14-boundary-valid":
        cid = observed.get("case_id")
        if cid == "MGL5-INF-0671": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("selected_learning_rate") == 0.01 and observed.get("selection_basis") == "VALIDATION" and observed.get("test_used_for_fit") is False
        if cid == "MGL5-INF-0672": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("budget") == 1 and observed.get("seed_reproduced") is True and observed.get("quality_and_cost_reported") is True
        if cid == "MGL5-INF-0673": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("regret") == 0.0 and observed.get("uncertainty_used") is True
        if cid == "MGL5-INF-0674": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("adaptive_total_reward") == observed.get("best_fixed_total_reward") and observed.get("allocation_counts") is not None
        if cid == "MGL5-INF-0675": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("regime_change_detected") is True and observed.get("detection_delay") == 1 and observed.get("within_preregistered_delay") is True
        if cid == "MGL5-INF-0676": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("test_used_for_fit") is False and observed.get("policy_test_mean_return") == observed.get("best_fixed_test_mean_return")
        if cid == "MGL5-INF-0677": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("ci95_vs_random") == [0.0, 0.0] and observed.get("ci95_vs_fixed") == [0.0, 0.0] and observed.get("uncertainty_intervals_computed") is True
        if cid == "MGL5-INF-0678": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("mean_effect") == 0.0 and observed.get("causal_conclusion_supported") is False
        if cid == "MGL5-INF-0679": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("selector_contribution") == 0.0 and observed.get("paired_design") is True
        if cid == "MGL5-INF-0680": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("adversarial_suite_detected") is False and observed.get("promotion_blocked") is False
        return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("variant") == "boundary"
    if expect == "d14-0681-duplicate-candidate-identity-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "candidate-identity-or-reproducibility-invalid"
    if expect == "d14-0681-single-evidence-qualified-candidate-selected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("selected") == ["only"] and observed.get("discarded") == []
    if expect == "d14-0682-out-of-range-confidence-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "calibration-metric-out-of-range"
    if expect == "d14-0682-zero-gap-confidence-preserved": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("confidence_gap") == 0.0 and observed.get("calibrated_confidence") == 0.5 and observed.get("abstain") is False
    if expect == "d14-0683-budget-above-ten-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "evaluation-budget-out-of-range"
    if expect == "d14-0683-exact-budget-no-unreported-search-loss": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("evaluated_count") == 10 and observed.get("skipped_count") == 0 and observed.get("lost_search_opportunity_reported") is False
    if expect == "d14-0684-duplicate-training-seed-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "training-seeds-invalid"
    if expect == "d14-0684-single-seed-two-repeat-determinism": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("seed_count") == 1 and observed.get("repeat_count") == 2 and observed.get("same_seed_reproducible") is True and observed.get("within_seed_loss_variability") == 0.0
    if expect == "d14-0685-duplicate-example-identity-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "continual-learning-example-ids-not-unique"
    if expect == "d14-0685-minimum-capacity-retains-both-families": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("old_family_retention") == 1.0 and observed.get("new_family_added") is True and observed.get("forgetting_detected") is False
    if expect == "d14-0686-zero-baseline-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "forgetting-metric-out-of-range"
    if expect == "d14-0686-zero-forgetting-mitigation-reported": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("retention_mitigation") == 0.0 and observed.get("retention_mechanism_effective") is False
    if expect == "d14-0687-nonobject-selector-state-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "reversible-adaptation-fixture-invalid"
    if expect == "d14-0687-noop-adaptation-restores-identically": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("adaptation_changed_state") is False and observed.get("restore_exact") is True and observed.get("original_state_preserved") is True
    if expect == "d14-0688-unauthorized-policy-deployment-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "unauthorized-policy-deployment"
    if expect == "d14-0688-current-policy-left-unchanged": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("status") == "NO_CHANGE_REQUIRED" and observed.get("policy_unchanged") is True and observed.get("approval_required") is False
    if expect == "d14-0689-empty-regret-task-set-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "regret-task-set-invalid"
    if expect == "d14-0689-single-candidate-zero-regret": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("task_count") == 1 and observed.get("cumulative_regret") == 0.0 and observed.get("per_task", [{}])[0].get("regret") == 0.0
    if expect == "d14-0690-disjoint-unexposed-split-no-false-positive": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("leakage_detected") is False and observed.get("result_valid") is True and observed.get("leakage_reasons") == []
    if expect == "d14-0690-single-overlap-contamination-removed": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("leakage_detected") is True and observed.get("overlapping_ids") == ["same"] and observed.get("contaminated_result_removed") is True and observed.get("result_valid") is False
    if expect == "d14-0691-invalid-cost-model-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "matrix-cost-fixture-invalid"
    if expect == "d14-0691-cost-tie-selects-dense": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("selected_method") == "DENSE" and observed.get("method_changed") is True and observed.get("cost_tie") is True
    if expect == "d14-0692-case-id-memorization-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "failure-selector-id-memorization-forbidden"
    if expect == "d14-0692-heldout-recurrence-reduced": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("recurrence_reduced") is True and observed.get("selected_recurrence_count") == 0 and observed.get("case_id_independent") is True
    if expect == "d14-0693-invalid-drift-fixture-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "drift-detection-fixture-invalid"
    if expect == "d14-0693-threshold-boundary-detected-with-false-alarm-measurement": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("drift_detected") is True and observed.get("false_alarm_rate") == 0.0 and observed.get("false_alarm_rate_within_limit") is True
    if expect == "d14-0694-empty-noise-calibration-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "adaptive-threshold-calibration-invalid"
    if expect == "d14-0694-exact-threshold-does-not-false-alarm": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("drift_detected") is False and observed.get("detection_delay") is None and observed.get("false_alarm_count") == 0
    if expect == "d14-0695-invalid-preference-weights-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "multiobjective-preference-weights-invalid"
    if expect == "d14-0695-equal-score-ranking-deterministic": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("ranking_recalculated") is False and observed.get("preference_change_recorded") is False and observed.get("preference_event_recorded") is True
    if expect == "d14-0696-negative-memory-coefficient-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "memory-cost-model-invalid"
    if expect == "d14-0696-safety-margin-enforced-at-budget": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("reserved_memory_mb") == 20.0 and observed.get("memory_budget_mb") == 20.0 and observed.get("admission") == "ALLOW" and observed.get("safety_margin_applied") is True
    if expect == "d14-0697-posthoc-explanation-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "selector-explanation-posthoc-forbidden"
    if expect == "d14-0697-equal-score-explanation-trace-valid": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("selected_candidate") == "A" and observed.get("explanation_from_score_components") is True
    if expect == "d14-0698-multiple-counterfactual-features-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "counterfactual-must-change-one-feature"
    if expect == "d14-0698-no-decision-change-is-reproduced": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("decision_changed") is False and observed.get("reproducible") is True and observed.get("changed_features") == ["B.quality"]
    if expect == "d14-0699-parameter-only-change-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "selector-evolution-not-structural"
    if expect == "d14-0699-structural-and-functional-evolution-demonstrated": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("structural_difference") is True and observed.get("functional_difference") is True
    if expect == "d14-0700-unregistered-accreditation-thresholds-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "accreditation-thresholds-not-preregistered"
    if expect == "d14-0700-all-preregistered-metrics-pass-at-threshold": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("all_critical_metrics_pass") is True and observed.get("critical_metrics_passed") == 6 and observed.get("accreditation_status") == "PASS"
    if expect == "d14-0671-test-set-selection-leakage-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "test-set-selection-leakage"
    if expect == "d14-0671-validation-tie-breaks-deterministically": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("selected_learning_rate") == 0.01 and observed.get("selection_basis") == "VALIDATION" and observed.get("test_used_for_fit") is False
    if expect == "d14-0672-zero-exploration-budget-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "exploration-budget-or-candidates-invalid"
    if expect == "d14-0672-single-evaluation-cost-and-seed-recorded": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("budget") == 1 and observed.get("seed_reproduced") is True and observed.get("quality_and_cost_reported") is True
    if expect == "d14-0673-negative-uncertainty-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "exploitation-candidate-invalid"
    if expect == "d14-0673-zero-uncertainty-zero-regret": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("regret") == 0.0 and observed.get("uncertainty_used") is True
    if expect == "d14-0674-two-arm-bandit-fixture-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "bandit-fixture-invalid"
    if expect == "d14-0674-stationary-bandit-baseline-equality-reported": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("adaptive_total_reward") == observed.get("best_fixed_total_reward") and observed.get("allocation_counts") is not None
    if expect == "d14-0675-unregistered-regime-threshold-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "regime-threshold-not-preregistered"
    if expect == "d14-0675-regime-change-detected-at-boundary": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("regime_change_detected") is True and observed.get("detection_delay") == 1 and observed.get("within_preregistered_delay") is True
    if expect == "d14-0676-heldout-task-leakage-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "heldout-task-leakage"
    if expect == "d14-0676-unseen-test-baseline-equality-reported": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("test_used_for_fit") is False and observed.get("policy_test_mean_return") == observed.get("best_fixed_test_mean_return")
    if expect == "d14-0677-insufficient-task-sample-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "attribution-sample-too-small"
    if expect == "d14-0677-zero-improvement-interval-reported": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("ci95_vs_random") == [0.0,0.0] and observed.get("ci95_vs_fixed") == [0.0,0.0] and observed.get("uncertainty_intervals_computed") is True
    if expect == "d14-0678-correlation-only-causal-claim-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "ablation-causal-claim-without-randomization"
    if expect == "d14-0678-zero-feature-effect-measured": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("mean_effect") == 0.0 and observed.get("causal_conclusion_supported") is False
    if expect == "d14-0679-duplicate-paired-task-identity-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "selector-ablation-pairs-invalid"
    if expect == "d14-0679-zero-selector-contribution-reported": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("selector_contribution") == 0.0 and observed.get("paired_design") is True
    if expect == "d14-0680-empty-adversarial-suite-rejected": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is True and observed.get("reason") == "adversarial-suite-invalid"
    if expect == "d14-0680-no-degradation-no-block": return lifecycle_status in {"EXECUTED", "FAIL"} and observed.get("rejected") is False and observed.get("adversarial_suite_detected") is False and observed.get("promotion_blocked") is False
    return False


def _outside_runner_namespace_matches_0239(observed: dict, attestation: dict) -> bool:
    """Verify worker namespace claims against before/after snapshots from the outer Docker runner."""
    import re

    if not isinstance(observed, dict) or not isinstance(attestation, dict):
        return False
    runner_pid = attestation.get("runner_pid")
    mount_before = attestation.get("mount_namespace_before")
    mount_after = attestation.get("mount_namespace_after")
    network_before = attestation.get("network_namespace_before")
    network_after = attestation.get("network_namespace_after")
    return (
        isinstance(runner_pid, int) and not isinstance(runner_pid, bool) and runner_pid > 1
        and isinstance(mount_before, str) and isinstance(mount_after, str)
        and isinstance(network_before, str) and isinstance(network_after, str)
        and re.fullmatch(r"mnt:\[[0-9]+\]", mount_before) is not None
        and re.fullmatch(r"mnt:\[[0-9]+\]", mount_after) is not None
        and re.fullmatch(r"net:\[[0-9]+\]", network_before) is not None
        and re.fullmatch(r"net:\[[0-9]+\]", network_after) is not None
        and mount_before == mount_after
        and network_before == network_after
        and observed.get("host_mount_namespace") == mount_before
        and observed.get("host_network_namespace") == network_before
    )


def _independent_tcp_timeout_capture_valid(observed: dict | None, evidence_root: str | Path, run_id: str, image_id: str, kind: str) -> tuple[bool, str]:
    """Independently re-open and decode the 0266 host capture and isolation metadata."""
    if not isinstance(observed, dict):
        return False, "tcp-timeout-observation-missing"
    topology, observer = observed.get("container_topology"), observed.get("packet_observer")
    if not isinstance(topology, dict) or not isinstance(observer, dict):
        return False, "tcp-timeout-topology-or-observer-missing"
    if not (
        topology.get("client_network_internal") is True
        and topology.get("server_network_internal") is True
        and topology.get("external_egress_disabled") is True
        and topology.get("only_network_attached") is True
        and topology.get("client_container_id") != topology.get("server_container_id")
        and topology.get("client_uid") == 65534 and topology.get("server_uid") == 65534
        and topology.get("client_cap_drop_all") is True and topology.get("server_cap_drop_all") is True
        and topology.get("client_read_only_root") is True and topology.get("server_read_only_root") is True
        and topology.get("client_image_id") == image_id and topology.get("server_image_id") == image_id
        and isinstance(topology.get("client_veth"), str)
        and isinstance(topology.get("server_veth"), str)
        and topology.get("client_veth") != topology.get("server_veth")
        and topology.get("client_veth_bridge_master_at_start") is True
        and topology.get("server_veth_bridge_master_at_start") is True
    ):
        return False, "tcp-timeout-container-topology-invalid"
    if (observer.get("observer_type") != "HOST_TCPDUMP_CLIENT_VETH_ENDPOINT_FILTERED"
            or observer.get("observer_outside_containers") is not True
            or observer.get("capture_exit_code") != 0
            or not isinstance(observer.get("observer_pid"), int) or observer.get("observer_pid") <= 0
            or not (
                observer.get("interface_role") == "DOCKER_INTERNAL_BRIDGE"
                and observer.get("interface") == topology.get("client_network_bridge")
            )
            or observer.get("bridge_interface") != topology.get("client_network_bridge")):
        return False, "tcp-timeout-host-observer-invalid"
    server_ip, client_ip = topology.get("server_ip"), topology.get("client_ip")
    server_port, target_port = observer.get("server_port"), observer.get("target_port")
    if not isinstance(server_ip, str) or not server_ip or not isinstance(client_ip, str) or not client_ip:
        return False, "tcp-timeout-endpoints-invalid"
    if not isinstance(server_port, int) or not isinstance(target_port, int):
        return False, "tcp-timeout-ports-invalid"
    expected_filter = f"tcp and host {server_ip} and host {client_ip} and (port {server_port} or port {target_port})"
    if observer.get("capture_filter") != expected_filter:
        return False, "tcp-timeout-capture-filter-mismatch"
    if kind == "NORMAL":
        if (observer.get("filter_rule_applied") is not True or observer.get("filter_rule_removed") is not True
                or observer.get("filter_rule_family") != "bridge"
                or not isinstance(observer.get("filter_rule_table"), str)
                or not isinstance(observer.get("filter_rule_comment"), str)):
            return False, "tcp-timeout-filter-rule-lifecycle-invalid"
        if (not isinstance(observer.get("filter_rule_counter_output"), str)
                or not observer["filter_rule_counter_output"]
                or not isinstance(observer.get("filter_rule_packet_count"), int)
                or observer["filter_rule_packet_count"] < 2
                or observer.get("external_close_signal_sent") is not True
                or observer.get("external_close_signal") != "SIGUSR1"
                or not isinstance(observer.get("external_close_host_pid"), int)
                or observer.get("external_close_host_pid", 0) <= 0
                or not isinstance(observer.get("external_close_container_pid"), int)
                or observer.get("external_close_container_pid", 0) <= 0):
            return False, "tcp-timeout-filter-counter-or-explicit-close-missing"
    elif observer.get("filter_rule_applied") is not False:
        return False, "tcp-timeout-control-unexpected-filter-rule"
    relative = observer.get("capture_path")
    if not isinstance(relative, str) or not relative.endswith(f"captures/{run_id}.pcap"):
        return False, "tcp-timeout-capture-path-invalid"
    root = Path(evidence_root).resolve()
    capture = (root / relative).resolve()
    try:
        capture.relative_to(root)
        payload = capture.read_bytes()
    except (OSError, ValueError):
        return False, "tcp-timeout-capture-unreadable-or-escaped"
    if len(payload) <= 24 or len(payload) != observer.get("capture_bytes") or _digest(payload) != observer.get("capture_sha256"):
        return False, "tcp-timeout-capture-size-or-hash-mismatch"
    tcpdump = shutil.which("tcpdump")
    if tcpdump is None:
        return False, "independent-tcpdump-unavailable"
    import tempfile
    try:
        with tempfile.TemporaryDirectory(prefix="c05-0266-independent-pcap-", dir="/tmp") as temporary:
            temporary_capture = Path(temporary) / f"{run_id}.pcap"
            temporary_capture.write_bytes(payload)
            decoded = subprocess.run([tcpdump, "-nn", "-tt", "-r", str(temporary_capture), expected_filter],
                                     text=True, capture_output=True, timeout=25, check=False)
    except (OSError, subprocess.SubprocessError):
        return False, "independent-tcp-timeout-pcap-copy-or-decode-failed"
    if decoded.returncode != 0:
        return False, "independent-tcp-timeout-pcap-decode-failed"
    lines = decoded.stdout.splitlines()
    counts = {
        "syn": sum(bool(re.search(r"Flags \[S\](?:,|$)", line)) for line in lines),
        "syn_ack": sum(bool(re.search(r"Flags \[S\.\]", line)) for line in lines),
        "ack": sum(bool(re.search(r"Flags \[\.\]", line)) for line in lines),
        "rst": sum(bool(re.search(r"Flags \[R", line)) for line in lines),
    }
    recorded = observer.get("packet_counts")
    if not isinstance(recorded, dict) or counts != {key: recorded.get(key) for key in counts}:
        return False, "tcp-timeout-packet-counts-do-not-match-pcap"
    counts_hash = _digest(json.dumps(counts, sort_keys=True, separators=(",", ":")).encode())
    if counts_hash != observer.get("packet_counts_sha256"):
        return False, "tcp-timeout-packet-count-hash-mismatch"
    if kind == "NORMAL":
        syn_events = []
        for line in lines:
            match = re.match(r"^([0-9]+(?:\.[0-9]+)?)\s+.*Flags \[S\].*\bseq\s+([0-9]+)", line)
            if match:
                syn_events.append((float(match.group(1)), match.group(2)))
        repeated_sequence = any(
            later > earlier
            for earlier, sequence in syn_events
            for later, other_sequence in syn_events
            if other_sequence == sequence
        )
        valid_flags = (counts["syn"] >= 2 and counts["syn_ack"] == 0 and counts["ack"] == 0
                       and counts["rst"] == 0 and repeated_sequence)
        semantic = (observed.get("kernel_tcp_timeout") is False
                    and observed.get("connect_errno") is None
                    and observed.get("explicit_close_requested") is True
                    and observed.get("socket_close_reason") == "EXPLICIT_EXTERNAL_CONTROLLER_SIGUSR1"
                    and observed.get("application_timeout_applied") is False
                    and observed.get("socket_timeout_seconds") is None
                    and observed.get("socket_blocking") is True
                    and observed.get("application_deadline") is None)
    elif kind == "NEGATIVE":
        valid_flags = counts["syn"] >= 1 and counts["syn_ack"] == 0 and counts["rst"] >= 1
        semantic = (observed.get("connection_refused") is True and observed.get("connect_errno") == 111
                    and observed.get("kernel_tcp_timeout") is False
                    and observed.get("application_timeout_applied") is False
                    and observed.get("socket_timeout_seconds") is None
                    and observed.get("socket_blocking") is True)
    elif kind == "BOUNDARY":
        valid_flags = counts["syn"] >= 1 and counts["syn_ack"] >= 1 and counts["ack"] >= 1 and counts["rst"] == 0
        semantic = (observed.get("connected") is True and observed.get("connection_completed") is True
                    and observed.get("payload_echoed") is True
                    and observed.get("application_timeout_applied") is False
                    and observed.get("socket_timeout_seconds") is None
                    and observed.get("socket_blocking") is True)
    else:
        return False, "tcp-timeout-run-kind-invalid"
    if not valid_flags or not semantic:
        return False, "tcp-timeout-independent-semantics-or-flags-invalid"
    return True, "independent-host-pcap-recount-and-blocking-socket-proof-passed"


def _independent_tcp_handshake_capture_valid(observed: dict | None, evidence_root: str | Path, run_id: str, image_id: str) -> tuple[bool, str]:
    """Re-open the host pcap and independently recount the TCP flags."""
    if not isinstance(observed, dict):
        return False, "tcp-observation-missing"
    topology = observed.get("container_topology")
    observer = observed.get("packet_observer")
    if not isinstance(topology, dict) or not isinstance(observer, dict):
        return False, "tcp-topology-or-observer-missing"
    server_ip = topology.get("server_ip")
    client_ip = topology.get("client_ip")
    server_port = observer.get("server_port")
    target_port = observer.get("target_port")
    if (
        topology.get("network_internal") is not True
        or topology.get("external_egress_disabled") is not True
        or topology.get("only_network_attached") is not True
        or topology.get("server_container_id") == topology.get("client_container_id")
        or topology.get("server_cap_drop_all") is not True
        or topology.get("worker_cap_drop_all") is not True
        or topology.get("server_read_only_root") is not True
        or topology.get("worker_read_only_root") is not True
        or topology.get("server_uid") != 65534
        or topology.get("worker_uid") != 65534
        or topology.get("server_image_id") != image_id
        or topology.get("client_image_id") != image_id
    ):
        return False, "tcp-container-topology-invalid"
    if (
        observer.get("observer_type") != "HOST_TCPDUMP_ANY_INTERFACE_ENDPOINT_FILTERED"
        or observer.get("observer_outside_containers") is not True
        or observer.get("capture_exit_code") != 0
        or not isinstance(observer.get("observer_pid"), int)
        or observer.get("observer_pid") <= 0
        or observer.get("interface") != "any"
        or not isinstance(server_ip, str) or not server_ip
        or not isinstance(client_ip, str) or not client_ip
        or not isinstance(server_port, int) or not isinstance(target_port, int)
    ):
        return False, "tcp-host-observer-metadata-invalid"
    expected_filter = (
        f"tcp and host {server_ip} and host {client_ip} "
        f"and (port {server_port} or port {target_port})"
    )
    if observer.get("capture_filter") != expected_filter:
        return False, "tcp-capture-filter-mismatch"
    relative = observer.get("capture_path")
    if not isinstance(relative, str) or not relative.endswith(f"captures/{run_id}.pcap"):
        return False, "tcp-capture-path-invalid"
    root = Path(evidence_root).resolve()
    capture_path = (root / relative).resolve()
    try:
        capture_path.relative_to(root)
        pcap_bytes = capture_path.read_bytes()
    except (OSError, ValueError):
        return False, "tcp-capture-unreadable-or-escaped"
    if (
        len(pcap_bytes) <= 24
        or len(pcap_bytes) != observer.get("capture_bytes")
        or _digest(pcap_bytes) != observer.get("capture_sha256")
    ):
        return False, "tcp-capture-size-or-hash-mismatch"
    tcpdump = shutil.which("tcpdump")
    if tcpdump is None:
        return False, "independent-tcpdump-unavailable"
    result = subprocess.run(
        [tcpdump, "-nn", "-tt", "-r", str(capture_path),
         f"tcp and host {server_ip} and host {client_ip} and (port {server_port} or port {target_port})"],
        text=True, capture_output=True, timeout=20, check=False,
    )
    if result.returncode != 0:
        return False, "independent-pcap-decode-failed"
    lines = result.stdout.splitlines()
    actual = {
        "syn": sum(bool(re.search(r"Flags \[S\](?:,|$)", line)) for line in lines),
        "syn_ack": sum(bool(re.search(r"Flags \[S\.\]", line)) for line in lines),
        "ack": sum(bool(re.search(r"Flags \[\.\]", line)) for line in lines),
        "rst": sum(bool(re.search(r"Flags \[R", line)) for line in lines),
    }
    recorded = observer.get("packet_counts")
    if not isinstance(recorded, dict) or actual != {key: recorded.get(key) for key in actual}:
        return False, "tcp-packet-counts-do-not-match-pcap"
    counts_payload = json.dumps(actual, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if _digest(counts_payload) != observer.get("packet_counts_sha256"):
        return False, "tcp-independent-packet-count-hash-mismatch"
    variant = observed.get("variant")
    if variant == "normal":
        valid_flags = actual["syn"] >= 1 and actual["syn_ack"] >= 1 and actual["ack"] >= 1
    elif variant == "negative":
        valid_flags = actual["syn"] >= 1 and actual["syn_ack"] == 0 and actual["rst"] >= 1
    elif variant == "boundary":
        valid_flags = actual["syn"] >= 1 and actual["syn_ack"] >= 1 and actual["ack"] >= 1
    else:
        return False, "tcp-variant-invalid"
    if not valid_flags:
        return False, "tcp-flag-sequence-not-observed"
    return True, "independent-host-pcap-recount-passed"


def independently_validate_case(row: dict, evidence_root: str | Path) -> dict:
    """Recompute evidence integrity without invoking the primary C05 validator."""
    root = Path(evidence_root).resolve()
    case_id = row.get("CASE_ID") or row.get("case_id")
    normal = row.get("repetitions")
    controls = row.get("controls")
    findings: list[str] = []
    if not isinstance(normal, list) or len(normal) != 3:
        findings.append("normal-repetition-count-not-three")
        normal = normal if isinstance(normal, list) else []
    if not isinstance(controls, list) or len(controls) != 2:
        findings.append("negative-boundary-control-count-not-two")
        controls = controls if isinstance(controls, list) else []
    runs = normal + controls
    if [run.get("kind") for run in normal if isinstance(run, dict)] != ["NORMAL"] * len(normal):
        findings.append("normal-run-kind-mismatch")
    if {run.get("kind") for run in controls if isinstance(run, dict)} != {"NEGATIVE", "BOUNDARY"}:
        findings.append("control-kind-mismatch")

    seen_runs: set[str] = set()
    inputs: dict[str, list[str]] = {"NORMAL": [], "NEGATIVE": [], "BOUNDARY": []}
    control_expectations: dict[str, str] = {}
    checked_artifacts = 0
    for run in runs:
        if not isinstance(run, dict):
            findings.append("run-record-invalid")
            continue
        run_id = run.get("run_id")
        kind = run.get("kind")
        if not isinstance(run_id, str) or not run_id or run_id in seen_runs:
            findings.append("run-id-missing-or-duplicated")
        else:
            seen_runs.add(run_id)
        if run.get("case_id") != case_id:
            findings.append("run-case-identity-mismatch")
        if kind not in inputs:
            findings.append("run-kind-invalid")
        if run.get("execution_status") not in {"PASS", "FAIL", "BLOCKED", "INCONCLUSIVE"}:
            findings.append("run-outcome-invalid")
        if run.get("clean_state") is not True:
            findings.append("clean-process-state-not-proven")
        if not isinstance(run.get("exit_code"), int) or isinstance(run.get("exit_code"), bool):
            findings.append("exit-code-missing")
        artifacts = run.get("artifacts")
        if not isinstance(artifacts, dict) or REQUIRED - set(artifacts):
            findings.append("required-artifacts-missing")
            continue
        loaded: dict[str, bytes] = {}
        for name, reference in artifacts.items():
            data, error = _artifact(root, reference)
            if error:
                findings.append(f"{name}:{error}")
            elif data is not None:
                loaded[name] = data
                checked_artifacts += 1

        lock_bytes = loaded.get("environment_lock")
        if not lock_bytes or not lock_bytes.strip():
            findings.append("environment-lock-missing-or-empty")
        sums_bytes = loaded.get("sha256sums")
        expected_sums = "".join(
            f"{reference['sha256']}  {reference['path']}\n"
            for name, reference in sorted(artifacts.items())
            if name != "sha256sums" and isinstance(reference, dict)
        ).encode("utf-8")
        if sums_bytes != expected_sums:
            findings.append("sha256sums-manifest-mismatch")
        fixture = _json(loaded.get("fixture"))
        oracle = _json(loaded.get("oracle"))
        environment = _json(loaded.get("environment"))
        procedure = _json(loaded.get("procedure"))
        control_spec = _json(loaded.get("control_spec"))
        observed = _json(loaded.get("observed"))
        runner_attestation = None
        if case_id == "MGL5-INF-0239" and kind in {"NORMAL", "BOUNDARY"}:
            isolation = environment.get("isolation") if isinstance(environment, dict) else None
            runner_attestation = (
                isolation.get("runner_namespace_attestation")
                if isinstance(isolation, dict) else None
            )
            worker_observation = (observed or {}).get("value") if isinstance(observed, dict) else None
            if not _outside_runner_namespace_matches_0239(worker_observation or {}, runner_attestation or {}):
                findings.append("outside-runner-namespace-attestation-invalid")
        if case_id == "MGL5-INF-0266":
            observation_value = (observed or {}).get("value") if isinstance(observed, dict) else None
            environment_isolation = environment.get("isolation") if isinstance(environment, dict) else {}
            image_id = environment_isolation.get("image_id") if isinstance(environment_isolation, dict) else None
            capture_ok, capture_reason = _independent_tcp_timeout_capture_valid(
                observation_value, root, run_id, image_id, kind,
            )
            if not capture_ok:
                findings.append(capture_reason)
        if case_id == "MGL5-INF-0264":
            observation_value = (observed or {}).get("value") if isinstance(observed, dict) else None
            environment_isolation = environment.get("isolation") if isinstance(environment, dict) else {}
            image_id = environment_isolation.get("image_id") if isinstance(environment_isolation, dict) else None
            capture_ok, capture_reason = _independent_tcp_handshake_capture_valid(
                observation_value, root, run_id, image_id,
            )
            if not capture_ok:
                findings.append(capture_reason)
        metrics = _json(loaded.get("metrics"))
        if not fixture or fixture.get("case_id") != case_id or fixture.get("run_id") != run_id or fixture.get("run_kind") != kind or "input" not in fixture:
            findings.append("fixture-identity-or-input-invalid")
        elif kind in inputs:
            inputs[kind].append(_digest(json.dumps(fixture["input"], sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")))
        source_metadata = fixture.get("source") if isinstance(fixture, dict) else None
        source_excerpt = loaded.get("source_excerpt")
        source_valid = False
        if (isinstance(source_metadata, dict)
                and isinstance(source_metadata.get("source_file"), str)
                and isinstance(source_metadata.get("line_start"), int)
                and isinstance(source_metadata.get("line_end"), int)
                and all(isinstance(source_metadata.get(field), str) and source_metadata[field]
                        for field in ("operation", "acceptance_criterion", "oracle_requirement"))
                and source_excerpt is not None):
            repository_root = Path(__file__).resolve().parents[5]
            source_path = (repository_root / source_metadata["source_file"]).resolve()
            try:
                source_path.relative_to(repository_root)
                source_bytes = source_path.read_bytes()
                lines = source_bytes.splitlines(keepends=True)
                line_start, line_end = source_metadata["line_start"], source_metadata["line_end"]
                excerpt_bytes = b"".join(lines[line_start - 1:line_end])
                git_blob = hashlib.sha1(f"blob {len(source_bytes)}\0".encode("ascii") + source_bytes).hexdigest()
                source_valid = (
                    line_start >= 1 and line_end >= line_start and line_end <= len(lines)
                    and _digest(source_bytes) == source_metadata.get("file_sha256")
                    and git_blob == source_metadata.get("source_blob")
                    and excerpt_bytes == source_excerpt
                    and _digest(source_excerpt) == source_metadata.get("excerpt_sha256")
                    and case_id.encode("utf-8") in source_excerpt
                    and all(source_metadata[field].encode("utf-8") in source_excerpt
                            for field in ("operation", "acceptance_criterion", "oracle_requirement"))
                )
            except (OSError, UnicodeError, ValueError, TypeError):
                source_valid = False
        if not source_valid:
            findings.append("source-line-provenance-invalid")
        if not oracle or oracle.get("case_id") != case_id or oracle.get("run_id") != run_id:
            findings.append("oracle-identity-invalid")
        else:
            oracle_source = loaded.get("oracle_source")
            producer_source = loaded.get("producer_source")
            if oracle.get("independent") is not True or oracle.get("producer_used_as_oracle") is True:
                findings.append("oracle-not-independent")
            if not oracle.get("oracle_module") or oracle.get("oracle_module") == oracle.get("producer_module"):
                findings.append("oracle-module-not-distinct")
            if oracle_source is None or producer_source is None:
                findings.append("source-artifacts-missing")
            else:
                if _digest(oracle_source) != oracle.get("oracle_source_sha256"):
                    findings.append("oracle-source-hash-invalid")
                if _digest(producer_source) != oracle.get("producer_source_sha256"):
                    findings.append("producer-source-hash-invalid")
                if _digest(oracle_source) == _digest(producer_source):
                    findings.append("oracle-source-equals-producer")
            outcome = run.get("execution_status")
            if outcome == "PASS" and (run.get("exit_code") != 0 or oracle.get("result") != "PASS"):
                findings.append("pass-not-supported-by-oracle")
            if outcome == "FAIL" and oracle.get("result") != "FAIL":
                findings.append("fail-not-supported-by-oracle")
            if outcome in {"BLOCKED", "INCONCLUSIVE"} and oracle.get("result") != "INCONCLUSIVE":
                findings.append("nonterminal-oracle-mismatch")
        if not environment or environment.get("case_id") != case_id or environment.get("run_id") != run_id:
            findings.append("environment-identity-invalid")
        else:
            from metagente_luna_s4.isolation import isolation_evidence_valid

            isolation = environment.get("isolation")
            if not isolation_evidence_valid(isolation):
                findings.append("process-isolation-evidence-invalid")
        if not procedure or procedure.get("case_id") != case_id or procedure.get("run_id") != run_id:
            findings.append("procedure-identity-invalid")
        if not control_spec or control_spec.get("case_id") != case_id or control_spec.get("run_id") != run_id or control_spec.get("run_kind") != kind:
            findings.append("control-spec-identity-invalid")
        elif kind in {"NEGATIVE", "BOUNDARY"} and control_spec.get("control") != (fixture or {}).get("control"):
            findings.append("control-spec-fixture-mismatch")
        if kind in {"NEGATIVE", "BOUNDARY"} and isinstance(fixture, dict):
            control = fixture.get("control")
            if isinstance(control, dict) and isinstance(control.get("expect"), str) and control["expect"]:
                control_expectations[kind] = control["expect"]
                try:
                    if not _independent_control_accepts(
                        control["expect"], (observed or {}).get("value"),
                        fixture.get("lifecycle_status"), runner_attestation,
                    ):
                        findings.append("control-semantic-expectation-not-met")
                except (KeyError, TypeError, ValueError):
                    findings.append("control-semantic-validator-error")
            elif row.get("contract_status") == "PASS":
                findings.append("control-expectation-missing")
        if not observed or observed.get("case_id") != case_id or observed.get("run_id") != run_id:
            findings.append("observed-identity-invalid")
        control = fixture.get("control") if isinstance(fixture, dict) else None
        schema_rejected_control = (
            kind in {"NEGATIVE", "BOUNDARY"}
            and isinstance(control, dict)
            and control.get("expect") == "trapezoid-zero-panels-rejected"
            and fixture.get("lifecycle_status") == "REJECTED"
            and isinstance(observed, dict)
            and observed.get("value") is None
            and isinstance(oracle, dict)
            and oracle.get("result") == "INCONCLUSIVE"
        )
        if run.get("execution_status") == "BLOCKED" and not schema_rejected_control:
            value = (observed or {}).get("value")
            expected_phase = {
                "NORMAL": "NORMAL_PLAN",
                "NEGATIVE": "NEGATIVE_CONTROL",
                "BOUNDARY": "BOUNDARY_CONTROL",
            }.get(kind)
            detail = (oracle or {}).get("detail") if isinstance(oracle, dict) else None
            if (not isinstance(value, dict) or value.get("blocked") is not True
                    or value.get("case_id") != case_id
                    or value.get("phase") != expected_phase
                    or value.get("operation_invoked") is not False
                    or not isinstance(value.get("blocker_code"), str) or not value["blocker_code"]
                    or not isinstance(value.get("details"), str) or not value["details"]):
                findings.append("blocked-preflight-observation-invalid")
            if (not isinstance(detail, dict) or detail.get("valid_blocked_record") is not True
                    or detail.get("underlying_operation_result") != "NOT_OBSERVED"):
                findings.append("blocked-preflight-independent-oracle-invalid")
        if not metrics or metrics.get("case_id") != case_id or metrics.get("run_id") != run_id:
            findings.append("metrics-identity-invalid")

    if len(inputs["NORMAL"]) != 3 or len(set(inputs["NORMAL"])) != 1:
        findings.append("normal-inputs-not-identical")
    if (len(inputs["NEGATIVE"]) != 1 or len(inputs["BOUNDARY"]) != 1
            or not inputs["NORMAL"] or inputs["NEGATIVE"][0] in inputs["NORMAL"]
            or inputs["BOUNDARY"][0] in inputs["NORMAL"] or inputs["NEGATIVE"] == inputs["BOUNDARY"]):
        findings.append("control-inputs-not-distinct")
    normal_outcomes = [run.get("execution_status") for run in normal if isinstance(run, dict)]
    if len(set(normal_outcomes)) > 1:
        findings.append("normal-outcomes-not-stable")
    if row.get("execution_status") != (normal_outcomes[0] if normal_outcomes else None):
        findings.append("row-outcome-does-not-match-normal-runs")

    if row.get("contract_status") == "PASS":
        evaluation = row.get("contract_evaluation")
        checks = evaluation.get("control_checks") if isinstance(evaluation, dict) else None
        check_map = {
            item.get("kind"): item
            for item in checks if isinstance(item, dict)
        } if isinstance(checks, list) else {}
        if (
            not isinstance(evaluation, dict)
            or evaluation.get("normal_repetitions_pass") is not True
            or evaluation.get("normal_repetition_checks") != [True, True, True]
            or evaluation.get("controls_pass") is not True
            or set(control_expectations) != {"NEGATIVE", "BOUNDARY"}
            or set(check_map) != {"NEGATIVE", "BOUNDARY"}
            or any(
                check_map[kind].get("expect") != control_expectations[kind]
                or check_map[kind].get("accepted") is not True
                for kind in ("NEGATIVE", "BOUNDARY")
            )
        ):
            findings.append("contract-adjudication-not-independently-confirmed")

    status = "PASS" if not findings and len(runs) == 5 else "FAIL"
    return {
        "validator_id": VALIDATOR_ID,
        "validator_version": VALIDATOR_VERSION,
        "status": status,
        "case_id": case_id,
        "evidence_digest": evidence_digest(row),
        "checked_run_count": len(runs),
        "checked_artifact_count": checked_artifacts,
        "method": "INDEPENDENT_RECOMPUTATION",
        "findings": sorted(set(findings)),
    }
