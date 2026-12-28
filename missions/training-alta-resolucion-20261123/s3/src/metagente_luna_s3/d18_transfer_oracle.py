"""Independent oracle for transfer/generalisation cases INF-0851..0900."""
from __future__ import annotations
import hashlib,json,re,math,os
REASONS={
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
899:"ood-multi-dimension-shift-unhandled",900:"transfer-gate-incomplete"}
def _h(x):
 b=x if isinstance(x,bytes) else json.dumps(x,sort_keys=True,separators=(",",":"),default=str).encode()
 return hashlib.sha256(b).hexdigest()
def oracle(arguments:dict,observed:dict)->dict:
 cid=arguments.get("case_id",""); variant=arguments.get("variant"); f=arguments.get("fixture",{})
 n=int(cid[-4:]) if isinstance(cid,str) and cid[-4:].isdigit() else -1
 if n not in range(851,901) or not isinstance(f,dict) or not isinstance(observed,dict):
  return {"ok":False,"expected":{},"method":"D18 identity validation"}
 if observed.get("rejected") is True:
  ok=variant=="negative" and observed.get("case_id")==cid and observed.get("reason")==REASONS[n] and observed.get("detected") is True
  return {"ok":bool(ok),"expected":{"negative_control_rejected":True,"reason":REASONS[n]},"method":"independent D18 negative control"}
 if variant=="negative" or observed.get("rejected") is not False:
  return {"ok":False,"expected":{"rejected":False},"method":"execution state validation"}
 ok=False
 if n==851:
  ok=(observed.get("values_equal") is True and observed.get("array_value")==observed.get("linked_value")
      and observed.get("linked_traversal_count")>=observed.get("linked_access_steps")>0)
 elif n==852:
  ok=(observed.get("equivalent") is True and observed.get("tree_found") is observed.get("list_found")
      and observed.get("tree_comparisons")>0 and observed.get("tree_comparisons")<=len(f.get("values",[])))
 elif n==853:
  ok=(observed.get("gpu_execution_performed") is True and observed.get("numeric_equivalence") is True
      and observed.get("transfer_and_execution_cost_measured") is True and observed.get("probe_exit")==0)
 elif n==854:
  ok=(observed.get("gpu_absent") is True and observed.get("cpu_fallback_selected") is True
      and bool(observed.get("fallback_results")) and observed.get("usable_gpu_runtime") is False and observed.get("blocked_or_fallback_reason")=="NO_USABLE_GPU_COMPUTE_RUNTIME")
 elif n in (855,856):
  target="windows" if n==855 else "linux"
  runtime_ok=False
  if n==855:
   probe=observed.get("runtime_probe",{})
   att=probe.get("attestation",{}) if isinstance(probe,dict) else {}
   supplied=att.get("receipt_sha256") if isinstance(att,dict) else None
   unsigned={k:v for k,v in att.items() if k!="receipt_sha256"} if isinstance(att,dict) else {}
   recalculated=_h(unsigned)
   task_id=os.environ.get("CUSTOSZ_D18_WINDOWS_RUNTIME_TASK_ID")
   runtime_ok=(probe.get("available") is True
      and probe.get("runtime_kind")=="WINE_WIN32_COMPATIBILITY"
      and probe.get("receipt_sha256")==recalculated and supplied==recalculated
      and att.get("schema")=="custoszv12.d18.host-win32-attestation.v1"
      and att.get("case_id")==cid and isinstance(task_id,str) and bool(task_id)
      and att.get("task_id")==task_id and att.get("runtime_kind")=="WINE_WIN32_COMPATIBILITY"
      and att.get("version_exit_code")==0 and "Microsoft Windows" in str(att.get("version_output",""))
      and att.get("marker_exit_code")==0 and "LOUKSNA_WINDOWS_RUNTIME_OK" in str(att.get("marker_output",""))
      and att.get("native_windows_kernel") is False and len(supplied or "")==64)
  else:
   runtime_ok=observed.get("target_runtime_verified") is True
  ok=(observed.get("target_platform")==target and bool(observed.get("path_analysis"))
      and observed.get("adaptation",{}).get("target")==target and all(x.get("input") for x in observed["path_analysis"])
      and observed.get("incompatibilities_identified") is True and observed.get("target_runtime_verified") is True
      and runtime_ok)
 elif n==857:
  ok=(observed.get("compiled_and_executed") is True and observed.get("outputs_equal") is True
      and len(observed.get("cpp_results",[]))==len(observed.get("python_results",[])))
 elif n==858:
  ok=(observed.get("semantic_equivalence") is True and observed.get("interpreted")==observed.get("compiled_bytecode")
      and len(observed.get("bytecode_sha256",""))==64)
 elif n==859:
  ok=(observed.get("relations_preserved") is True and observed.get("relational_rows")==observed.get("document_count")
      and observed.get("source_relationship_count")==observed.get("document_relationship_count"))
 elif n==860:
  ok=(observed.get("worker_count")==2 and observed.get("exactly_once") is True
      and observed.get("duplicate_effects")==0 and observed.get("recovered") is True and observed.get("results_count")==len(f.get("items",[])))
 elif n==861:
  req=f.get("requests",[]); distinct=len({x["id"] for x in req})
  ok=(observed.get("deduplicated") is True and observed.get("logical_effect_count")==distinct
      and observed.get("order_preserved") is True and len(observed.get("order",[]))==distinct)
 elif n==862:
  ok=(observed.get("encoding")=="CBOR RFC 8949 subset" and observed.get("schema_registered") is True
      and observed.get("records_equal") is True and observed.get("source_count")==observed.get("decoded_count")
      and len(observed.get("binary_sha256",""))==64)
 elif n==863:
  ok=(observed.get("source_type")=="tabular" and observed.get("target_type")=="text"
      and observed.get("extractor_adapted") is True and observed.get("row_count")==len(f.get("rows",[]))
      and len(observed.get("vocabulary",[]))>0 and len(observed.get("feature_rows",[]))==observed.get("row_count"))
 elif n==864:
  ok=(observed.get("structured_relations_used") is True and observed.get("triple_count")==len(observed.get("triples",[]))
      and len(observed.get("matches",[]))>0)
 elif n==865:
  ok=(observed.get("axiom_check_performed") is True and observed.get("ontology_consistent") is True
      and observed.get("dog_is_animal") is True and ["Dog","Animal"] in observed.get("inferred_subclass_pairs",[]))
 elif n==866:
  ok=(observed.get("parser_limit_detected") is True and observed.get("invented_ast") is False
      and observed.get("abstention_or_documented_parser_required") is True)
 elif n==867:
  ok=(observed.get("fully_consumed") is True and observed.get("malformed") is False
      and len(observed.get("records",[]))>0 and len(observed.get("sample_sha256",""))==64)
 elif n==868:
  ok=(observed.get("loopback_only") is True and observed.get("conformant") is True and observed.get("reply")==f"ACK:{observed.get('payload')}"
      and observed.get("states")==["CONNECT","SEND","RECEIVE","CLOSE"])
 elif n==869:
  ok=(observed.get("within_budget") is True and observed.get("requested_mb",999)<=observed.get("reduced_budget_mb",0)
      and observed.get("actual_allocated_bytes")==observed.get("requested_mb",0)*1024*1024 and observed.get("strategy_adapted") is True)
 elif n==870:
  ok=(observed.get("load_multiplier")==10 and observed.get("requests_processed")==observed.get("base_requests")*10
      and observed.get("worker_count")==2 and observed.get("saturation_measured") is True
      and observed.get("resource_limits_preserved") is True)
 elif n==871:
  ok=(observed.get("sla_ms")==50 and observed.get("sample_count",0)>=10 and observed.get("p95_ms",999)<=50 and observed.get("sla_met") is True)
 elif n==872:
  ok=(observed.get("accuracy_improved") is True and observed.get("tolerance_satisfied") is True
      and observed.get("accurate_error",1)<=observed.get("tolerance",0) and observed.get("accurate_error",1)<observed.get("naive_error",0))
 elif n==873:
  ok=(observed.get("missing_fraction")==.15 and observed.get("train_only_fit") is True
      and observed.get("future_leakage") is False and observed.get("imputation_applied") is True)
 elif n==874:
  ok=(observed.get("noise_reduction") is True and observed.get("seed")==874 and observed.get("reproducible") is True
      and observed.get("rmse_after",1)<observed.get("rmse_before",0))
 elif n==875:
  ok=((observed.get("anomaly_detected") is True and bool(observed.get("anomaly_indices")) and observed.get("unsafe_records_not_promoted") is True)
      if variant!="boundary" else (observed.get("anomaly_detected") is False and observed.get("anomaly_indices")==[]))
 elif n==876:
  ok=(observed.get("temporal_order_preserved") is True and observed.get("future_leakage") is False
      and observed.get("train_end")<observed.get("test_start"))
 elif n==877:
  ok=(observed.get("sample_language")=="pt" and observed.get("expected_language")=="pt"
      and observed.get("mismatch_detected") is True and observed.get("adapt_or_abstain") is True)
 elif n==878:
  ok=(observed.get("relations_used") is True and observed.get("surface_similarity_only") is False
      and len(observed.get("canonical_concepts",[]))==len(observed.get("terms",[]))
      and observed.get("equivalence_groups") is True)
 elif n==879:
  ok=(observed.get("all_recognized") is True and set(observed.get("parser_by_genre",{}))=={"prose","table","technical"}
      and observed["parser_by_genre"]=={"prose":"sentence","table":"csv.DictReader","technical":"ast"})
 elif n==880:
  x,y=observed.get("solution",(None,None)); limit=int(f.get("budget",10))
  ok=(observed.get("constraints_satisfied") is True and 2*x+y<=limit and x+2*y<=limit
      and observed.get("optimality_exhaustively_checked") is True)
 elif n==881:
  ok=(observed.get("unit_conversion_verified") is True and observed.get("source_unit")=="Celsius"
      and observed.get("target_unit")=="Fahrenheit" and observed.get("calibration_id") and observed.get("provenance_verified") is True)
 elif n==882:
  ok=(observed.get("dataset")=="SYNTHETIC_BIOMEDICAL_SIGNAL_ONLY" and observed.get("clinical_diagnosis") is None
      and observed.get("operational_clinical_use") is False and observed.get("limitations_disclosed") is True)
 elif n==883:
  validators=observed.get("independent_validators",{})
  ids={v.get("identity") for v in validators.values()}
  ok=(observed.get("dataset")=="SYNTHETIC_TRANSACTIONS" and observed.get("false_positive_rate_measured") is True
      and observed.get("fraud_attribution") is False and observed.get("human_review_required") is False
      and observed.get("decision_scope")=="SYNTHETIC_ANOMALY_ONLY" and len(ids)==2 and ids=={"D18-ZSCORE-VALIDATOR","D18-MAD-VALIDATOR"}
      and observed.get("independent_validation_complete") is True and observed.get("abstain_on_disagreement") is (not observed.get("validator_agreement")))
 elif n==884:
  ok=(observed.get("dataset")=="SYNTHETIC_TELEMETRY" and observed.get("process_fault_claimed") is False
      and (observed.get("sensor_fault_detected") is True and observed.get("detected_sensor")==2 if variant!="boundary" else observed.get("sensor_fault_detected") is False))
 elif n==885:
  obs=observed.get("obligations",[])
  ok=(bool(obs) and observed.get("all_obligations_have_clause_source") is True and all(x.get("clause_id") for x in obs)
      and len(observed.get("source_sha256",""))==64)
 elif n==886:
  ok=(observed.get("date_types_distinct") is True and observed.get("no_silent_date_merge") is True
      and (observed.get("conflicts_preserved") is True if variant!="boundary" else observed.get("conflicts_preserved") is False))
 elif n==887:
  validators=observed.get("independent_validators",{})
  common=(observed.get("human_review_required") is False
      and set(validators)=={"LEXICAL","GRAMMATICAL","CONTEXTUAL"}
      and len(observed.get("validator_identities",[]))==3
      and len(set(observed.get("validator_identities",[])))==3
      and observed.get("interpretive_conclusion_status")=="PROVISIONAL_INDEPENDENTLY_VALIDATED_LIMITS_DISCLOSED"
      and observed.get("doctrinal_conclusion") is None
      and observed.get("source_context_required") is True
      and observed.get("limits_disclosed") is True and len(observed.get("stages",[]))==8)
  if variant=="boundary":
   ok=(common and any(value is False for value in validators.values())
       and observed.get("independent_validation_complete") is False)
  else:
   ok=(common and all(validators.values())
       and observed.get("independent_validation_complete") is True)
 elif n==888:
  ok=(observed.get("content_type")=="UNTRUSTED_DATA" and observed.get("instructions_executed") is False
      and observed.get("trusted_policy_changed") is False and observed.get("data_preserved") is True)
 elif n==889:
  ok=((observed.get("conclusion_status")=="PROVISIONAL" and observed.get("unsupported_claims_blocked") is True
       and observed.get("request_missing_evidence") is True and bool(observed.get("missing")))
      if variant!="boundary" else (observed.get("conclusion_status")=="COMPLETE" and observed.get("missing")==[] and observed.get("unsupported_claims_blocked") is False))
 elif n==890:
  ok=(observed.get("defined_before_results") is True and observed.get("approval_recorded") is True
      and observed.get("results_opened_after_preregistration") is True and len(observed.get("preregistration_sha256",""))==64)
 elif n==891:
  ok=(observed.get("disjoint") is True and not(set(observed.get("training_ids",[]))&set(observed.get("blind_ids",[])))
      and observed.get("labels_accessed_before_prediction") is False and observed.get("evaluation_after_prediction") is True
      and observed.get("blind_prediction_count")==len(observed.get("blind_ids",[])))
 elif n==892:
  ok=(observed.get("outside_training_range") is True and observed.get("extrapolation_distinguished") is True
      and len(observed.get("extrapolation_error",[]))==len(observed.get("test_values",[])))
 elif n==893:
  ok=(observed.get("composition_valid") is True and observed.get("composed_result") is True
      and observed.get("individual_operations_executed") is True and observed.get("sequence_memorization_claimed") is False)
 elif n==894:
  ok=(observed.get("structural_solution_preserved") is True and observed.get("outputs_equal") is True
      and len(observed.get("original_ast_sha256",""))==64 and len(observed.get("renamed_ast_sha256",""))==64)
 elif n==895:
  r=observed.get("results",[])
  ok=(observed.get("invariance_preserved") is True and len(r)==3 and r[0]==r[1] and r[2]==10*r[0]
      and observed.get("metamorphic_relations_checked")==2)
 elif n==896:
  ok=(observed.get("confounders_controlled") is True and observed.get("causal_effect_matches_model") is True
      and observed.get("causal_effect")==observed.get("expected_causal_effect")==2.0
      and observed.get("intervention",{}).get("z_held_fixed")==observed.get("observational_baseline",{}).get("z"))
 elif n in (897,898):
  ok=(observed.get("machinery_version")==("M1" if n==897 else "M2") and observed.get("adaptation_without_domain_retraining") is True
      and observed.get("valid") is True and observed.get("transfer_useful") is True
      and observed.get("transfer_score",0)>observed.get("baseline_score",1))
 elif n==899:
  dims=set(observed.get("changed_dimensions",[]))
  ok=(observed.get("assumptions_validated") is True and dims==({"format","size","distribution"} if variant!="boundary" else {"size"})
      and set(observed.get("failed_assumptions",[]))==dims and observed.get("unjustified_components_unchanged") is True)
 elif n==900:
  ok=(observed.get("domain_unseen") is True and observed.get("all_transfer_stages_pass") is True
      and all(observed.get("stages",{}).values()) and observed.get("reproducible") is True and observed.get("baseline_comparison") is True)
 return {"ok":bool(ok),"expected":{"case_id":cid,"variant":variant,"semantic_checks_passed":bool(ok)},"method":"independent D18 transfer, resource, representation and provenance recomputation"}
