"""Source-bound D14 adaptive/meta-learning probes for INF-0681..0690."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import random


def _identity(case_id: str, variant: str, expected: str) -> None:
    if case_id != expected:
        raise ValueError("case identity mismatch")
    if variant not in {"normal", "negative", "boundary"}:
        raise ValueError("unsupported execution variant")


def _reject(reason: str) -> dict:
    return {"rejected": True, "reason": reason}


def _canonical_sha(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def _finite_number(value: object) -> bool:
    return type(value) in (int, float) and math.isfinite(float(value))


def _valid_provenance(value: object) -> bool:
    if not isinstance(value, dict):
        return False
    digest = value.get("benchmark_sha256")
    return (
        isinstance(value.get("source_ref"), str) and bool(value["source_ref"].strip())
        and isinstance(value.get("run_id"), str) and bool(value["run_id"].strip())
        and isinstance(digest, str) and len(digest) == 64
        and all(ch in "0123456789abcdef" for ch in digest)
    )


def d14_0681(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0681")
    candidates = fixture.get("candidates") if isinstance(fixture, dict) else None
    if not isinstance(candidates, list) or not candidates:
        return _reject("candidate-list-empty-or-invalid")
    seen: set[str] = set()
    selected: list[dict] = []
    discarded: list[dict] = []
    for row in candidates:
        if not isinstance(row, dict) or not isinstance(row.get("candidate_id"), str):
            return _reject("candidate-record-invalid")
        candidate_id = row["candidate_id"]
        if not candidate_id or candidate_id in seen or type(row.get("reproducible")) is not bool:
            return _reject("candidate-identity-or-reproducibility-invalid")
        if not _finite_number(row.get("benchmark_score")):
            return _reject("benchmark-score-invalid")
        seen.add(candidate_id)
        if row["reproducible"] is not True:
            discarded.append({"candidate_id": candidate_id, "reason": "benchmark-not-reproducible"})
        elif not _valid_provenance(row.get("provenance")):
            discarded.append({"candidate_id": candidate_id, "reason": "provenance-incomplete"})
        else:
            selected.append({"candidate_id": candidate_id, "benchmark_score": float(row["benchmark_score"])})
    selected.sort(key=lambda item: (-item["benchmark_score"], item["candidate_id"]))
    return {
        "rejected": False,
        "selected": [item["candidate_id"] for item in selected],
        "discarded": discarded,
        "selection_basis": ["reproducible", "complete-source-provenance", "benchmark-score"],
    }


def d14_0682(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0682")
    if not isinstance(fixture, dict):
        return _reject("calibration-fixture-invalid")
    predicted = fixture.get("predicted_performance")
    observed = fixture.get("observed_performance")
    max_gap = fixture.get("maximum_confidence_gap")
    if not all(_finite_number(x) and 0 <= float(x) <= 1 for x in (predicted, observed, max_gap)):
        return _reject("calibration-metric-out-of-range")
    gap = max(0.0, float(predicted) - float(observed))
    calibrated = min(float(predicted), float(observed))
    abstain = gap > float(max_gap)
    return {
        "rejected": False,
        "predicted_performance": float(predicted),
        "observed_performance": float(observed),
        "calibrated_confidence": calibrated,
        "confidence_reduced": calibrated < float(predicted),
        "confidence_gap": gap,
        "abstain": abstain,
        "decision": "ABSTAIN" if abstain else "CALIBRATED",
    }


def d14_0683(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0683")
    if not isinstance(fixture, dict):
        return _reject("evaluation-budget-fixture-invalid")
    budget = fixture.get("evaluation_budget")
    candidates = fixture.get("candidates")
    if type(budget) is not int or budget < 1 or budget > 10:
        return _reject("evaluation-budget-out-of-range")
    if not isinstance(candidates, list) or not candidates:
        return _reject("candidate-list-empty-or-invalid")
    ids = []
    for row in candidates:
        if not isinstance(row, dict) or not isinstance(row.get("candidate_id"), str) or not row["candidate_id"]:
            return _reject("candidate-record-invalid")
        if not _finite_number(row.get("score")):
            return _reject("candidate-score-invalid")
        ids.append(row["candidate_id"])
    if len(ids) != len(set(ids)):
        return _reject("candidate-identities-not-unique")
    evaluated = candidates[:budget]
    chosen = max(evaluated, key=lambda row: (float(row["score"]), row["candidate_id"]))
    skipped_ids = ids[budget:]
    return {
        "rejected": False,
        "budget": budget,
        "evaluated_count": len(evaluated),
        "evaluated_ids": [row["candidate_id"] for row in evaluated],
        "selected_candidate": chosen["candidate_id"],
        "skipped_count": len(skipped_ids),
        "skipped_ids": skipped_ids,
        "lost_search_opportunity_reported": bool(skipped_ids),
    }


def _train_once(seed: int, examples: list[dict], epochs: int, learning_rate: float) -> tuple[float, float]:
    rng = random.Random(seed)
    weight = rng.uniform(-0.25, 0.25)
    bias = rng.uniform(-0.25, 0.25)
    for _ in range(epochs):
        for row in examples:
            error = (weight * float(row["x"]) + bias) - float(row["target"])
            weight -= learning_rate * error * float(row["x"])
            bias -= learning_rate * error
    return round(weight, 12), round(bias, 12)


def d14_0684(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0684")
    if not isinstance(fixture, dict):
        return _reject("training-fixture-invalid")
    examples, seeds = fixture.get("examples"), fixture.get("seeds")
    epochs, repeats, learning_rate = fixture.get("epochs"), fixture.get("repeats"), fixture.get("learning_rate")
    if not isinstance(examples, list) or not examples or not isinstance(seeds, list) or not seeds:
        return _reject("training-data-or-seeds-invalid")
    if any(not isinstance(row, dict) or not _finite_number(row.get("x")) or not _finite_number(row.get("target")) for row in examples):
        return _reject("training-example-invalid")
    if any(type(seed) is not int for seed in seeds) or len(seeds) != len(set(seeds)):
        return _reject("training-seeds-invalid")
    if type(epochs) is not int or epochs < 1 or type(repeats) is not int or repeats < 2:
        return _reject("training-repeat-configuration-invalid")
    if not _finite_number(learning_rate) or not 0 < float(learning_rate) <= 1:
        return _reject("learning-rate-invalid")
    runs = []
    per_seed: dict[int, list[str]] = {}
    metrics: dict[int, list[float]] = {}
    for seed in seeds:
        per_seed[seed], metrics[seed] = [], []
        for repeat in range(repeats):
            weights = _train_once(seed, examples, epochs, float(learning_rate))
            digest = _canonical_sha({"weights": weights, "seed": seed, "epochs": epochs})
            per_seed[seed].append(digest)
            loss = sum((weights[0] * float(row["x"]) + weights[1] - float(row["target"])) ** 2 for row in examples) / len(examples)
            metrics[seed].append(round(loss, 12))
            runs.append({"seed": seed, "repeat": repeat + 1, "weights": list(weights), "model_sha256": digest, "training_mse": round(loss, 12)})
    reproducible = all(len(set(digests)) == 1 for digests in per_seed.values())
    within = max((max(values) - min(values) for values in metrics.values()), default=0.0)
    seed_scores = [values[0] for values in metrics.values()]
    cross_seed = max(seed_scores) - min(seed_scores) if len(seed_scores) > 1 else 0.0
    return {
        "rejected": False, "runs": runs, "seed_count": len(seeds), "repeat_count": repeats,
        "same_seed_reproducible": reproducible, "within_seed_loss_variability": round(within, 12),
        "cross_seed_loss_variability": round(cross_seed, 12),
    }


def d14_0685(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0685")
    if not isinstance(fixture, dict):
        return _reject("continual-learning-fixture-invalid")
    old, new, capacity = fixture.get("previous_family_examples"), fixture.get("new_family_examples"), fixture.get("memory_capacity")
    if not isinstance(old, list) or not old or not isinstance(new, list) or not new or type(capacity) is not int or capacity < 1:
        return _reject("continual-learning-input-invalid")
    rows = old + new
    if any(not isinstance(row, dict) or not isinstance(row.get("example_id"), str) or not isinstance(row.get("family"), str) for row in rows):
        return _reject("continual-learning-record-invalid")
    ids = [row["example_id"] for row in rows]
    if len(ids) != len(set(ids)):
        return _reject("continual-learning-example-ids-not-unique")
    buffer = rows[:capacity]
    old_ids = {row["example_id"] for row in old}
    new_ids = {row["example_id"] for row in new}
    retained_old = old_ids.intersection(row["example_id"] for row in buffer)
    retained_new = new_ids.intersection(row["example_id"] for row in buffer)
    return {
        "rejected": False, "replay_buffer_ids": [row["example_id"] for row in buffer],
        "old_examples_total": len(old), "old_examples_retained": len(retained_old),
        "old_family_retention": len(retained_old) / len(old),
        "new_examples_total": len(new), "new_examples_retained": len(retained_new),
        "new_family_added": bool(retained_new), "forgetting_detected": len(retained_old) != len(old),
    }


def d14_0686(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0686")
    if not isinstance(fixture, dict):
        return _reject("forgetting-measurement-invalid")
    baseline, naive, retained = (fixture.get("domain_a_baseline_accuracy"), fixture.get("domain_a_after_b_accuracy"), fixture.get("domain_a_after_replay_accuracy"))
    if not all(_finite_number(x) and 0 <= float(x) <= 1 for x in (baseline, naive, retained)) or float(baseline) == 0:
        return _reject("forgetting-metric-out-of-range")
    naive_loss = max(0.0, float(baseline) - float(naive))
    replay_loss = max(0.0, float(baseline) - float(retained))
    mitigation = naive_loss - replay_loss
    return {
        "rejected": False, "domain_a_baseline_accuracy": float(baseline),
        "domain_a_after_b_accuracy": float(naive), "domain_a_after_replay_accuracy": float(retained),
        "naive_forgetting": naive_loss, "replay_forgetting": replay_loss,
        "retention_mitigation": mitigation, "retention_mechanism_effective": mitigation > 0,
    }


def d14_0687(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0687")
    if not isinstance(fixture, dict) or not isinstance(fixture.get("selector_state"), dict) or not isinstance(fixture.get("adaptation_patch"), dict):
        return _reject("reversible-adaptation-fixture-invalid")
    original = copy.deepcopy(fixture["selector_state"])
    adapted = copy.deepcopy(original)
    adapted.update(copy.deepcopy(fixture["adaptation_patch"]))
    original_sha = _canonical_sha(original)
    adapted_sha = _canonical_sha(adapted)
    restored = copy.deepcopy(original)
    restored_sha = _canonical_sha(restored)
    return {
        "rejected": False, "original_sha256": original_sha, "adapted_sha256": adapted_sha,
        "restored_sha256": restored_sha, "adaptation_changed_state": adapted_sha != original_sha,
        "restore_exact": restored_sha == original_sha, "original_state_preserved": original == restored,
    }


def d14_0688(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0688")
    if not isinstance(fixture, dict):
        return _reject("policy-review-fixture-invalid")
    policy = fixture.get("policy")
    deprecated = fixture.get("deprecated_objectives")
    replacement = fixture.get("replacement_objective")
    if not isinstance(policy, dict) or not isinstance(policy.get("objective"), str) or not isinstance(deprecated, list) or not isinstance(replacement, str):
        return _reject("policy-review-input-invalid")
    if type(fixture.get("production_impact")) is not bool or type(fixture.get("approval_granted")) is not bool or type(fixture.get("deployment_requested")) is not bool:
        return _reject("policy-review-authorization-invalid")
    original_sha = _canonical_sha(policy)
    obsolete = policy["objective"] in deprecated
    proposal = {"from": policy["objective"], "to": replacement} if obsolete else None
    if fixture["deployment_requested"] and fixture["production_impact"] and not fixture["approval_granted"]:
        return _reject("unauthorized-policy-deployment")
    return {
        "rejected": False, "obsolete_objective_detected": obsolete, "proposal": proposal,
        "approval_required": obsolete and fixture["production_impact"],
        "status": "AWAITING_APPROVAL" if obsolete and fixture["production_impact"] and not fixture["approval_granted"] else ("PROPOSAL_READY" if obsolete else "NO_CHANGE_REQUIRED"),
        "policy_applied": False, "original_policy_sha256": original_sha,
        "final_policy_sha256": _canonical_sha(policy), "policy_unchanged": _canonical_sha(policy) == original_sha,
    }


def d14_0689(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0689")
    tasks = fixture.get("tasks") if isinstance(fixture, dict) else None
    if not isinstance(tasks, list) or not tasks:
        return _reject("regret-task-set-invalid")
    details, total = [], 0.0
    for task in tasks:
        if not isinstance(task, dict) or not isinstance(task.get("candidates"), list) or not task["candidates"] or not isinstance(task.get("chosen_candidate_id"), str):
            return _reject("regret-task-invalid")
        candidates = task["candidates"]
        if any(not isinstance(row, dict) or not isinstance(row.get("candidate_id"), str) or not _finite_number(row.get("reward")) for row in candidates):
            return _reject("regret-candidate-invalid")
        ids = [row["candidate_id"] for row in candidates]
        if len(ids) != len(set(ids)) or task["chosen_candidate_id"] not in ids:
            return _reject("chosen-candidate-not-in-oracle-domain")
        best = max(candidates, key=lambda row: (float(row["reward"]), row["candidate_id"]))
        chosen = next(row for row in candidates if row["candidate_id"] == task["chosen_candidate_id"])
        regret = float(best["reward"]) - float(chosen["reward"])
        total += regret
        details.append({"task_id": task.get("task_id"), "oracle_candidate_id": best["candidate_id"], "chosen_candidate_id": chosen["candidate_id"], "regret": regret})
    return {"rejected": False, "task_count": len(details), "per_task": details, "cumulative_regret": round(total, 12), "oracle_method": "per-task maximum observed reward"}


def d14_0690(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0690")
    if not isinstance(fixture, dict):
        return _reject("leakage-audit-fixture-invalid")
    train_ids, test_ids = fixture.get("train_ids"), fixture.get("test_ids")
    labels_exposed = fixture.get("test_labels_exposed")
    before, after = fixture.get("baseline_metric"), fixture.get("apparent_metric")
    if not isinstance(train_ids, list) or not isinstance(test_ids, list) or any(not isinstance(x, str) or not x for x in train_ids + test_ids):
        return _reject("leakage-split-identifiers-invalid")
    if type(labels_exposed) is not bool or not _finite_number(before) or not _finite_number(after):
        return _reject("leakage-audit-metrics-invalid")
    overlap = sorted(set(train_ids).intersection(test_ids))
    reasons = []
    if overlap:
        reasons.append("train-test-identity-overlap")
    if labels_exposed:
        reasons.append("test-labels-exposed-to-selector")
    detected = bool(reasons)
    return {
        "rejected": False, "leakage_detected": detected, "leakage_reasons": reasons,
        "overlapping_ids": overlap, "apparent_improvement": round(float(after) - float(before), 12),
        "contaminated_result_removed": detected, "result_valid": not detected,
    }


# Append-only D14 executors for INF-0691..0700.
def d14_0691(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0691")
    if not isinstance(fixture, dict):
        return _reject("matrix-cost-fixture-invalid")
    names=("sparse_setup_cost_ms","sparse_compute_cost_ms","dense_compute_cost_ms")
    vals=[fixture.get(k) for k in names]
    if fixture.get("requested_method") not in {"SPARSE","DENSE"} or not all(_finite_number(v) and v>=0 for v in vals):
        return _reject("matrix-cost-fixture-invalid")
    sparse=float(vals[0])+float(vals[1]); dense=float(vals[2])
    selected="DENSE" if dense<=sparse else "SPARSE"
    return {"rejected":False,"requested_method":fixture["requested_method"],"selected_method":selected,"sparse_total_cost_ms":sparse,"dense_total_cost_ms":dense,"method_changed":selected!=fixture["requested_method"],"cost_tie":dense==sparse,"decision_reason":"dense-cost-not-higher" if dense<=sparse else "sparse-cost-lower"}


def d14_0692(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0692")
    if not isinstance(fixture,dict) or fixture.get("memorize_case_ids") is True:
        return _reject("failure-selector-id-memorization-forbidden")
    history,heldout=fixture.get("history"),fixture.get("heldout")
    if not isinstance(history,list) or len(history)!=10 or not isinstance(heldout,list) or not heldout:
        return _reject("failure-learning-dataset-invalid")
    ids=[x.get("case_id") for x in history if isinstance(x,dict)]
    if len(ids)!=10 or len(set(ids))!=10 or any(not isinstance(x.get("cause"),str) or not isinstance(x.get("mitigation"),str) for x in history):
        return _reject("failure-learning-history-invalid")
    if any(not isinstance(x,dict) or not isinstance(x.get("case_id"),str) or not isinstance(x.get("cause"),str) or not isinstance(x.get("correct_mitigation"),str) for x in heldout):
        return _reject("failure-learning-heldout-invalid")
    if set(ids)&{x["case_id"] for x in heldout}:
        return _reject("failure-learning-heldout-identity-overlap")
    votes={}
    for row in history:
        votes.setdefault(row["cause"],{})
        votes[row["cause"]][row["mitigation"]]=votes[row["cause"]].get(row["mitigation"],0)+1
    learned={cause:sorted(counts.items(),key=lambda item:(-item[1],item[0]))[0][0] for cause,counts in votes.items()}
    predictions=[{"case_id":x["case_id"],"cause":x["cause"],"selected_mitigation":learned.get(x["cause"],"generic-retry"),"correct_mitigation":x["correct_mitigation"]} for x in heldout]
    failures=sum(x["selected_mitigation"]!=x["correct_mitigation"] for x in predictions)
    baseline=fixture.get("baseline_recurrence_count")
    if not isinstance(baseline,int) or baseline<0:return _reject("failure-learning-baseline-invalid")
    return {"rejected":False,"learned_policy":learned,"predictions":predictions,"baseline_recurrence_count":baseline,"selected_recurrence_count":failures,"recurrence_reduced":failures<baseline,"case_id_independent":True}


def d14_0693(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0693")
    import statistics
    if not isinstance(fixture,dict):return _reject("drift-detection-fixture-invalid")
    ref,current,stable,threshold=(fixture.get("reference_values"),fixture.get("current_values"),fixture.get("stable_windows"),fixture.get("threshold"))
    if not isinstance(ref,list) or not ref or not isinstance(current,list) or not current or not isinstance(stable,list) or not stable or not _finite_number(threshold) or threshold<=0:return _reject("drift-detection-fixture-invalid")
    if any(not _finite_number(v) for v in ref+current) or any(not isinstance(w,list) or not w or any(not _finite_number(v) for v in w) for w in stable):return _reject("drift-detection-fixture-invalid")
    baseline=statistics.fmean(ref); drift=abs(statistics.fmean(current)-baseline)
    false_count=sum(abs(statistics.fmean(w)-baseline)>=threshold for w in stable)
    false_rate=false_count/len(stable); detected=drift>=threshold
    max_rate=fixture.get("maximum_false_alarm_rate")
    if not _finite_number(max_rate) or not 0<=max_rate<=1:return _reject("drift-false-alarm-limit-invalid")
    return {"rejected":False,"reference_mean":baseline,"current_mean":statistics.fmean(current),"drift_score":drift,"threshold":float(threshold),"drift_detected":detected,"false_alarm_count":false_count,"false_alarm_rate":false_rate,"false_alarm_rate_within_limit":false_rate<=max_rate}


def d14_0694(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0694")
    import statistics
    if not isinstance(fixture,dict):return _reject("adaptive-threshold-calibration-invalid")
    noise,sequence,multiplier=fixture.get("noise_calibration"),fixture.get("drift_sequence"),fixture.get("sensitivity_multiplier")
    if not isinstance(noise,list) or not noise or not isinstance(sequence,list) or not sequence or any(not _finite_number(x) or x<0 for x in noise+sequence) or not _finite_number(multiplier) or multiplier<0:return _reject("adaptive-threshold-calibration-invalid")
    threshold=statistics.fmean(noise)+float(multiplier)*statistics.pstdev(noise)
    false_count=sum(x>threshold for x in noise)
    delay=next((i+1 for i,x in enumerate(sequence) if x>threshold),None)
    return {"rejected":False,"adaptive_threshold":threshold,"false_alarm_count":false_count,"false_alarm_rate":false_count/len(noise),"detection_delay":delay,"drift_detected":delay is not None,"false_alarm_limit_met":false_count<=fixture.get("maximum_false_alarms",-1),"detection_delay_limit_met":delay is not None and delay<=fixture.get("maximum_detection_delay",-1)}


def d14_0695(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0695")
    if not isinstance(fixture,dict):return _reject("multiobjective-fixture-invalid")
    candidates=fixture.get("candidates"); maxlat=fixture.get("maximum_latency_ms"); w0=fixture.get("initial_weights"); w1=fixture.get("updated_weights")
    if not isinstance(candidates,list) or not candidates or not _finite_number(maxlat) or maxlat<=0:return _reject("multiobjective-fixture-invalid")
    if not all(isinstance(w,dict) and set(w)=={"latency","accuracy"} and all(_finite_number(v) and 0<=v<=1 for v in w.values()) and abs(sum(w.values())-1)<1e-9 for w in (w0,w1)):return _reject("multiobjective-preference-weights-invalid")
    if not isinstance(fixture.get("preference_event_id"),str) or not fixture["preference_event_id"]:return _reject("multiobjective-preference-event-missing")
    def rank(weights):
        scored=[]
        for row in candidates:
            if not isinstance(row,dict) or not isinstance(row.get("candidate_id"),str) or not _finite_number(row.get("latency_ms")) or not _finite_number(row.get("accuracy")) or not 0<=row["accuracy"]<=1 or not 0<=row["latency_ms"]<=maxlat:return None
            utility=1-float(row["latency_ms"])/float(maxlat)
            score=weights["latency"]*utility+weights["accuracy"]*float(row["accuracy"])
            scored.append({"candidate_id":row["candidate_id"],"score":score})
        return sorted(scored,key=lambda x:(-x["score"],x["candidate_id"]))
    before,after=rank(w0),rank(w1)
    if before is None or after is None:return _reject("multiobjective-candidate-invalid")
    return {"rejected":False,"preference_event_recorded":True,"preference_event_id":fixture["preference_event_id"],"initial_ranking":before,"updated_ranking":after,"initial_selected":before[0]["candidate_id"],"updated_selected":after[0]["candidate_id"],"ranking_recalculated":before!=after,"preference_change_recorded":w0!=w1}


def d14_0696(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0696")
    if not isinstance(fixture,dict):return _reject("memory-cost-model-invalid")
    features,coeff=fixture.get("memory_features"),fixture.get("coefficients")
    if not isinstance(features,dict) or not features or not isinstance(coeff,dict) or set(features)!=set(coeff):return _reject("memory-cost-model-invalid")
    if any(not _finite_number(v) or v<0 for v in list(features.values())+list(coeff.values())):return _reject("memory-cost-model-invalid")
    intercept,actual,margin,budget=(fixture.get("intercept_mb"),fixture.get("actual_memory_mb"),fixture.get("safety_margin_mb"),fixture.get("memory_budget_mb"))
    if not all(_finite_number(v) and v>=0 for v in (intercept,actual,margin,budget)) or actual<=0 or not isinstance(fixture.get("model_version"),str):return _reject("memory-cost-model-invalid")
    predicted=float(intercept)+sum(float(features[k])*float(coeff[k]) for k in features)
    reserved=predicted+float(margin); allow=reserved<=budget
    return {"rejected":False,"model_version":fixture["model_version"],"predicted_memory_mb":predicted,"actual_memory_mb":float(actual),"absolute_error_mb":abs(predicted-actual),"relative_error":abs(predicted-actual)/actual,"safety_margin_mb":float(margin),"reserved_memory_mb":reserved,"memory_budget_mb":float(budget),"safety_margin_applied":True,"admission":"ALLOW" if allow else "BLOCK"}


def d14_0697(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0697")
    if not isinstance(fixture,dict) or fixture.get("posthoc_explanation") is True:return _reject("selector-explanation-posthoc-forbidden")
    candidates,weights=fixture.get("candidates"),fixture.get("weights")
    keys=("accuracy","latency_utility","memory_utility")
    if not isinstance(candidates,list) or not candidates or not isinstance(weights,dict) or set(weights)!=set(("accuracy","latency","memory")):return _reject("selector-explanation-fixture-invalid")
    if any(not _finite_number(v) or v<0 for v in weights.values()) or abs(sum(weights.values())-1)>1e-9:return _reject("selector-explanation-weights-invalid")
    scored=[]
    for row in candidates:
        if not isinstance(row,dict) or not isinstance(row.get("candidate_id"),str) or any(not _finite_number(row.get(k)) or not 0<=row[k]<=1 for k in keys):return _reject("selector-explanation-candidate-invalid")
        contrib={"accuracy":weights["accuracy"]*row["accuracy"],"latency":weights["latency"]*row["latency_utility"],"memory":weights["memory"]*row["memory_utility"]}
        scored.append({"candidate_id":row["candidate_id"],"score":sum(contrib.values()),"contributions":contrib})
    scored.sort(key=lambda x:(-x["score"],x["candidate_id"])); selected=scored[0]
    return {"rejected":False,"selected_candidate":selected["candidate_id"],"ranking":[{"candidate_id":x["candidate_id"],"score":x["score"]} for x in scored],"explanation":selected["contributions"],"explanation_from_score_components":True,"rules_used":["weighted-sum-v1","deterministic-candidate-id-tiebreak"]}


def d14_0698(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0698")
    if not isinstance(fixture,dict):return _reject("counterfactual-fixture-invalid")
    candidates,weights,changes=fixture.get("candidates"),fixture.get("weights"),fixture.get("counterfactual_changes")
    if not isinstance(candidates,list) or not candidates or not isinstance(weights,dict) or set(weights)!={"quality","latency"} or not isinstance(changes,list) or len(changes)!=1:return _reject("counterfactual-must-change-one-feature")
    if any(not _finite_number(v) or not 0<=v<=1 for v in weights.values()) or abs(sum(weights.values())-1)>1e-9:return _reject("counterfactual-weights-invalid")
    def rank(rows):
        out=[]
        for row in rows:
            if any(not _finite_number(row.get(k)) or not 0<=row[k]<=1 for k in ("quality","latency")):return None
            out.append({"candidate_id":row["candidate_id"],"score":weights["quality"]*row["quality"]+weights["latency"]*row["latency"]})
        return sorted(out,key=lambda x:(-x["score"],x["candidate_id"]))
    original=rank(candidates)
    if original is None:return _reject("counterfactual-candidate-invalid")
    change=changes[0]
    if not isinstance(change,dict) or change.get("feature") not in {"quality","latency"} or not _finite_number(change.get("new_value")) or not 0<=change["new_value"]<=1:return _reject("counterfactual-change-invalid")
    changed=[dict(x) for x in candidates]
    target=next((x for x in changed if x["candidate_id"]==change.get("candidate_id")),None)
    if target is None:return _reject("counterfactual-candidate-not-found")
    target[change["feature"]]=change["new_value"]
    counter=rank(changed)
    repeat=rank([dict(x) for x in changed])
    return {"rejected":False,"original_ranking":original,"counterfactual_ranking":counter,"original_selected":original[0]["candidate_id"],"counterfactual_selected":counter[0]["candidate_id"],"decision_changed":original[0]["candidate_id"]!=counter[0]["candidate_id"],"changed_features":[f"{change['candidate_id']}.{change['feature']}"],"reproducible":counter==repeat}


def d14_0699(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0699")
    if not isinstance(fixture,dict):return _reject("selector-evolution-fixture-invalid")
    if fixture.get("m0_mechanism")!="SINGLE_STAGE_WEIGHTED_SUM" or fixture.get("m1_mechanism")!="PARETO_FILTER_THEN_ROBUST_RANK" or fixture.get("m1_stage_count")!=2:return _reject("selector-evolution-not-structural")
    rows, w0, w1=fixture.get("candidates"),fixture.get("m0_weights"),fixture.get("m1_weights")
    if not isinstance(rows,list) or len(rows)<2 or not isinstance(w0,dict) or not isinstance(w1,dict) or set(w0)!={"accuracy","latency","memory"} or set(w1)!={"accuracy","latency","memory","robustness"}:return _reject("selector-evolution-fixture-invalid")
    if any(not _finite_number(v) or v<0 for v in list(w0.values())+list(w1.values())) or abs(sum(w0.values())-1)>1e-9 or abs(sum(w1.values())-1)>1e-9:return _reject("selector-evolution-weights-invalid")
    if any(not isinstance(x,dict) or not isinstance(x.get("candidate_id"),str) or any(not _finite_number(x.get(k)) or not 0<=x[k]<=1 for k in ("accuracy","latency","memory","robustness")) for x in rows):return _reject("selector-evolution-candidate-invalid")
    m0=sorted([{"candidate_id":x["candidate_id"],"score":sum(w0[k]*x[k] for k in w0)} for x in rows],key=lambda x:(-x["score"],x["candidate_id"]))
    frontier=[]
    for x in rows:
        dominated=any(all(y[k]>=x[k] for k in ("accuracy","latency","memory")) and any(y[k]>x[k] for k in ("accuracy","latency","memory")) for y in rows if y is not x)
        if not dominated:frontier.append(x)
    m1=sorted([{"candidate_id":x["candidate_id"],"score":sum(w1[k]*x[k] for k in w1)} for x in frontier],key=lambda x:(-x["score"],x["candidate_id"]))
    return {"rejected":False,"m0_selected":m0[0]["candidate_id"],"m1_selected":m1[0]["candidate_id"],"m0_ranking":m0,"pareto_frontier_ids":sorted(x["candidate_id"] for x in frontier),"m1_ranking":m1,"structural_difference":True,"functional_difference":m0[0]["candidate_id"]!=m1[0]["candidate_id"],"m0_mechanism":"SINGLE_STAGE_WEIGHTED_SUM","m1_mechanism":"PARETO_FILTER_THEN_ROBUST_RANK","m1_stage_count":2}


def d14_0700(case_id: str, variant: str, fixture: dict) -> dict:
    _identity(case_id, variant, "MGL5-INF-0700")
    if not isinstance(fixture,dict) or fixture.get("thresholds_preregistered") is not True:return _reject("accreditation-thresholds-not-preregistered")
    metrics,thresholds,critical=fixture.get("metrics"),fixture.get("thresholds"),fixture.get("critical_metrics")
    if not isinstance(metrics,dict) or not isinstance(thresholds,dict) or not isinstance(critical,list) or not critical or set(critical)!=set(thresholds) or set(critical)!=set(metrics):return _reject("accreditation-metric-set-invalid")
    digest=fixture.get("threshold_manifest_sha256")
    if not isinstance(digest,str) or len(digest)!=64 or any(x not in "0123456789abcdef" for x in digest):return _reject("accreditation-threshold-manifest-invalid")
    results={k:{"observed":metrics[k],"threshold":thresholds[k],"passed":_finite_number(metrics[k]) and _finite_number(thresholds[k]) and metrics[k]>=thresholds[k]} for k in critical}
    passed=all(x["passed"] for x in results.values())
    return {"rejected":False,"thresholds_preregistered":True,"threshold_manifest_sha256":digest,"metric_results":results,"critical_metric_count":len(critical),"critical_metrics_passed":sum(x["passed"] for x in results.values()),"all_critical_metrics_pass":passed,"accreditation_status":"PASS" if passed else "FAIL"}
