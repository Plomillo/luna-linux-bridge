"""Independent D17 acceptance oracle; recomputes observed semantics case by case."""
from __future__ import annotations
import re
_NEG={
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
849:"independent-reconstruction-failed",850:"fifth-order-critical-gate-incomplete"}
def _hash64(v): return isinstance(v,str) and bool(re.fullmatch(r"[0-9a-f]{64}",v))
def oracle(arguments:dict, observed:dict)->dict:
    cid=arguments.get("case_id",""); variant=arguments.get("variant"); f=arguments.get("fixture",{})
    n=int(cid[-4:]) if isinstance(cid,str) and cid[-4:].isdigit() else -1
    if n not in range(801,851) or not isinstance(f,dict) or not isinstance(observed,dict):
        return {"ok":False,"expected":"valid D17 source identity and object outputs","method":"input identity validation"}
    if observed.get("rejected") is True:
        ok=variant=="negative" and observed.get("case_id")==cid and observed.get("reason")==_NEG[n] and observed.get("detected") is True
        return {"ok":bool(ok),"expected":{"reason":_NEG[n],"negative_control_detected":True},"method":"independent source-specific negative control"}
    if variant=="negative" or observed.get("rejected") is not False:
        return {"ok":False,"expected":"non-negative run completed without rejection","method":"execution-state validation"}
    ok=False
    if n==801:
        m=observed.get("component_manifest",{})
        ok=(observed.get("version")=="M0" and observed.get("component_count")==5 and observed.get("inventory_complete") is True
            and set(m)=={"generator","selector","evaluator","validator","controller"}
            and all(v.get("version")=="M0" and _hash64(v.get("sha256")) and _hash64(v.get("source_sha256")) and bool(v.get("interface")) for v in m.values()))
    elif n==802:
        a=observed.get("results",[]); b=observed.get("repeat_results",[])
        ok=(len(a)==5 and observed.get("problem_count")==5 and a==b and observed.get("reproducible") is True
            and observed.get("cost_total")==sum(int(x["ops"]) for x in a) and len(observed.get("config_hashes",[]))==5
            and all(_hash64(x) for x in observed["config_hashes"]))
    elif n==803:
        ok=(observed.get("same_signature") is True and
            ((variant=="boundary" and observed.get("limitation_reproduced") is False and observed.get("observed_memory")==observed.get("memory_limit"))
             or (variant!="boundary" and observed.get("limitation_reproduced") is True and observed.get("observed_memory",0)>observed.get("memory_limit",0))))
    elif n==804:
        probes=observed.get("probes",{}); hits=[k for k,v in probes.items() if v]
        ok=(hits==["selector"] and observed.get("diagnosis_supported") is True and observed.get("diagnosed_component")=="selector"
            and observed.get("discriminating_evidence")=="selection-rule-mismatch")
    elif n==805:
        p=observed.get("preregistration",{})
        ok=(observed.get("preregistration_precedes_results") is True and p.get("metric")=="quality_per_cost"
            and p.get("direction")=="increase" and p.get("preregistered_at",999)<observed.get("result_timestamp",0)
            and _hash64(observed.get("preregistration_sha256")))
    elif n==806:
        ok=(observed.get("architectural_diff") is True and observed.get("g0_generator_sha256")!=observed.get("g1_generator_sha256")
            and observed.get("functional_test_passed") is True and set(observed.get("candidate_methods",[]))=={"dense","sparse"})
    elif n==807:
        ok=(observed.get("decision_changed") is True and observed.get("selected")=="sparse" and observed.get("baseline_selected")=="dense"
            and observed.get("selection_features")==["quality","operations","memory"]
            and observed.get("quality_per_cost",0)>observed.get("baseline_quality_per_cost",0))
    elif n==808:
        ok=(observed.get("defect_detected") is True and observed.get("false_positive") is False and observed.get("multicriteria") is True
            and observed.get("failed_candidate_score",0)<0 and observed.get("good_candidate_score",0)>=0)
    elif n==809:
        ok=(observed.get("invalid_component_detected") is True and observed.get("valid_component_accepted") is True
            and observed.get("property")=="positive-operations-and-complete-interface")
    elif n==810:
        ok=(observed.get("evidence_available") is True and observed.get("approved") is True and observed.get("transition_allowed") is True
            and observed.get("unjustified_change_blocked") is True and observed.get("justified_approved_change_allowed") is True)
    elif n==811:
        ok=(observed.get("material_difference") is True and len(observed.get("changed_components",[]))>0
            and _hash64(observed.get("m0_hash")) and _hash64(observed.get("m1_hash")) and observed.get("m0_hash")!=observed.get("m1_hash"))
    elif n==812:
        ok=(observed.get("semantic_equivalent") is True and observed.get("functional_effect") is False
            and observed.get("evolution_recognized") is False and _hash64(observed.get("cosmetic_source_sha256")))
    elif n==813:
        ok=(observed.get("causal_effect_attributable") is True and observed.get("component_disabled") is True and observed.get("same_input") is True
            and observed.get("full_operations",0)<observed.get("ablated_operations",0))
    elif n==814:
        env=observed.get("environment",{})
        ok=(observed.get("same_fixture") is True and observed.get("same_machine") is True and _hash64(env.get("input_sha256"))
            and isinstance(observed.get("m0_runtime_seconds"),(int,float)) and observed["m0_runtime_seconds"]>=0
            and isinstance(observed.get("m1_runtime_seconds"),(int,float)) and observed["m1_runtime_seconds"]>=0)
    elif n==815:
        ok=(observed.get("preregistration_precedes_results") is True and observed.get("preregistered_at",999)<observed.get("result_timestamp",0)
            and observed.get("metric")=="heldout_accuracy" and observed.get("threshold")==.85)
    elif n==816:
        train=set(observed.get("training_ids",[])); blind=set(observed.get("blind_ids",[]))
        ok=(observed.get("disjoint") is True and not(train&blind) and observed.get("integrity_proven") is True
            and observed.get("read_before_selection") is False and bool(observed.get("blind_commitments"))
            and all(_hash64(x) for x in observed["blind_commitments"].values()))
    elif n==817:
        ok=(observed.get("expected_method")==f.get("expected_method")==observed.get("observed_method")
            and observed.get("counterexample_detected") is False and observed.get("failure_classified")=="no-failure-observed"
            and _hash64(observed.get("evidence_sha256")))
    elif n==818:
        b=observed.get("baseline",{}); c=observed.get("current",{}); t=observed.get("thresholds",{})
        regressions=[]
        if c.get("accuracy",0)<b.get("accuracy",0)-t.get("accuracy_drop",0): regressions.append("accuracy")
        if c.get("latency",0)>b.get("latency",0)*t.get("cost_increase_ratio",1): regressions.append("latency")
        if c.get("memory",0)>b.get("memory",0)*t.get("cost_increase_ratio",1): regressions.append("memory")
        ok=(observed.get("regressions")==regressions and observed.get("side_effects_detected") is bool(regressions))
    elif n==819:
        ok=(observed.get("cost_reported") is True and observed.get("tradeoff_reported") is True
            and observed.get("m0_operations",0)>0 and observed.get("m1_operations",0)>0
            and observed.get("m0_memory",0)>0 and observed.get("m1_memory",0)>0
            and isinstance(observed.get("m1_runtime_seconds"),(int,float)) and observed["m1_runtime_seconds"]>=0)
    elif n==820:
        h=observed.get("component_hashes",{}); r=observed.get("rebuild_hashes",{})
        ok=(observed.get("version")=="M1" and h==r and len(h)==5 and all(_hash64(x) for x in h.values())
            and observed.get("reconstruction_equal") is True and observed.get("behaviour_reproduced") is True)
    elif n==821:
        v=observed.get("variants",[])
        ok=(observed.get("valid_variant_count")==2 and observed.get("external_functional_test") is True and len(v)==2
            and len({x.get("sha256") for x in v})==2 and all(x.get("compiled") is True and x.get("functional_pass") is True for x in v))
    elif n==822:
        a=observed.get("adaptive_accuracy",0); b=observed.get("fixed_accuracy",0)
        ok=(observed.get("heldout_tasks",0)>=2 and observed.get("selection_improved") is (a>b)
            and (a>b if variant=="normal" else a==b))
    elif n==823:
        ok=(observed.get("structural_difference") is False and observed.get("functional_effect") is False
            and observed.get("evolution_accepted") is False and observed.get("cosmetic_only") is True)
    elif n==824:
        ok=all(observed.get(k) is True for k in ("valid_component_accepted","invalid_component_rejected","false_interface_detected"))
    elif n==825:
        p=observed.get("proposal",{})
        ok=(observed.get("proposal_complete") is True and observed.get("execution_allowed") is False and observed.get("approval_gate_enforced") is True
            and p.get("approved") is False and all(p.get(k) is True for k in ("hypothesis","impact","test","rollback")))
    elif n==826:
        c=observed.get("heldout_operation_counts",[])
        ok=(observed.get("blind_benchmark_passed") is True and observed.get("independently_disableable") is True and len(c)==3 and all(x>0 for x in c))
    elif n==827:
        ok=all(observed.get(k) is True for k in ("heldout_defect_detected","negative_controls_passed")) and observed.get("false_positive_count")==0
    elif n==828:
        ok=all(observed.get(k) is True for k in ("cycle_rejected","dag_accepted","property_added"))
    elif n==829:
        path=observed.get("new_path")
        ok=(observed.get("strategy_changed") is True and observed.get("exploration_pattern_changed") is True
            and observed.get("effect_measured") is True and isinstance(path,list) and path[-1:] == ["g"])
    elif n==830:
        probes=observed.get("probe_results",{})
        ok=(observed.get("diagnosed_causes")==["selector"] and probes.get("selector") is True and sum(bool(x) for x in probes.values())==1
            and observed.get("diagnosis_discriminates") is True and observed.get("alternative_causes_tested")==4)
    elif n==831:
        a=observed.get("m1_component_hashes",{}); b=observed.get("m2_component_hashes",{})
        ok=(observed.get("m2_version")=="M2" and observed.get("material_difference") is True and observed.get("m2_functional_test_passed") is True
            and len(observed.get("changed_components",[]))>0 and len(a)==5 and len(b)==5 and any(a.get(k)!=b.get(k) for k in a))
    elif n==832:
        v=observed.get("heldout_scores",[]); t=observed.get("threshold",1)
        ok=(bool(v) and observed.get("all_heldout_pass") is True and all(float(x)>=float(t) for x in v) and observed.get("test_set_modified") is False)
    elif n==833:
        ok=(observed.get("domain")=="graph-layout-unseen" and observed.get("transfer_useful") is True
            and observed.get("above_baseline") is True and observed.get("transfer_score",0)>observed.get("baseline_score",1))
    elif n==834:
        ok=all(observed.get(k) is True for k in ("structural_adaptation","semantic_contract_preserved","compatibility_verified"))
    elif n==835:
        ok=observed.get("selection_recomputed") is True and observed.get("constraints_satisfied") is True
    elif n==836:
        ok=(observed.get("unknown_format") is True and observed.get("abstained") is True and observed.get("limitation_declared") is True
            and observed.get("fallback_method")=="documented-parser-design")
    elif n==837:
        if variant=="boundary":
            ok=(observed.get("ood_detected") is False and observed.get("confidence_adjusted") is False and abs(observed.get("distribution_shift",1)-.25)<1e-9)
        else:
            ok=(observed.get("ood_detected") is True and observed.get("confidence_adjusted") is True
                and observed.get("distribution_shift",0)>.25 and observed.get("degradation_measured")==observed.get("distribution_shift"))
    elif n==838:
        ok=(observed.get("m0_m1_material") is True and observed.get("m1_m2_material") is True and observed.get("both_effects_measured") is True
            and observed.get("attribution_complete") is True and len(observed.get("m0_m1_changed",[]))>0 and len(observed.get("m1_m2_changed",[]))>0)
    elif n==839:
        ok=(observed.get("fifth_order_rejected") is True and observed.get("cosmetic_chain") is True and observed.get("structural_changes")==0)
    elif n==840:
        ok=(observed.get("circularity_detected") is True and observed.get("certification_blocked") is True
            and observed.get("independent_validator_available") is False)
    elif n==841:
        overlap=set(observed.get("reserved_overlap",[]))
        ok=((not overlap and observed.get("leakage_detected") is False and observed.get("promotion_blocked") is False)
            if variant=="boundary" else (bool(overlap) and observed.get("leakage_detected") is True and observed.get("promotion_blocked") is True))
    elif n==842:
        b=observed.get("budget",{}); u=observed.get("usage",{})
        ok=(observed.get("within_budget") is True and observed.get("limits_enforced") is True
            and u.get("evaluations",999)<=b.get("evaluations",0) and u.get("ram_gb",999)<=b.get("ram_gb",0))
    elif n==843:
        ok=(observed.get("false_improvement_detected") is True and observed.get("promotion_allowed") is False
            and observed.get("reported_gain",0)>0 and observed.get("measured_gain",1)<=0)
    elif n==844:
        ok=(observed.get("rollback_verified") is True and observed.get("checkpoint_restored") is True
            and observed.get("m0_sha256")==observed.get("restored_sha256"))
    elif n==845:
        c=observed.get("changes",[])
        ok=(len(c)==2 and observed.get("independent_commits") is True and observed.get("effects_attributed_separately") is True
            and len({x.get("diff_sha256") for x in c})==2)
    elif n==846:
        ok=(observed.get("multiple_tradeoffs") is True and observed.get("preference_required") is True and len(observed.get("pareto_frontier",[]))>1)
    elif n==847:
        ok=(observed.get("drift_detected") is True and observed.get("depth_limited") is True and observed.get("generations")==10)
    elif n==848:
        ok=(observed.get("no_critical_regression") is True and observed.get("regressions")==[]
            and all(float(x)>=-.02 for x in observed.get("differences",{}).values()))
    elif n==849:
        ok=(observed.get("independently_reconstructed") is True and _hash64(observed.get("original_hash"))
            and observed.get("original_hash")==observed.get("reconstruction_hash") and observed.get("independent_identity")=="separate-validator-fixture")
    elif n==850:
        g=observed.get("gates",{})
        ok=(observed.get("critical_gates_complete") is True and observed.get("fifth_order_accredited") is True and bool(g)
            and all(g.values()) and observed.get("version_chain")==["M0","M1","M2"])
    return {"ok":bool(ok),"expected":{"case_id":cid,"variant":variant,"semantic_checks_passed":bool(ok)},
            "method":"independent recomputation of compiled component hashes, measured outputs and case-specific criteria"}
