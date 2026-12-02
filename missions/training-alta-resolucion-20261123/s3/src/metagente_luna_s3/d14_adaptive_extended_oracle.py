"""Independent D14 reference oracles for INF-0671–0680 and INF-0691–0700."""
from __future__ import annotations

import math
import random
import statistics
from collections import Counter


CASE_IDS = {f"MGL5-INF-{n:04d}" for n in (*range(671, 681), *range(691, 701))}


def _mean(values):
    return statistics.fmean(values) if values else 0.0


def _ci(values):
    if not values:
        return [0.0, 0.0]
    m = _mean(values)
    if len(values) == 1:
        return [m, m]
    margin = 1.96 * statistics.stdev(values) / math.sqrt(len(values))
    return [m - margin, m + margin]


def _verify_0671(f, o):
    rows = f["candidates"]
    best = sorted(rows, key=lambda x: (float(x["validation_loss"]), x["candidate_id"]))[0]
    return (not f.get("test_used_during_selection", False)
            and o.get("selected_candidate") == best["candidate_id"]
            and o.get("learning_rate") == float(best["learning_rate"])
            and o.get("selection_metric") == "validation_loss"
            and o.get("test_used_during_selection") is False)


def _verify_0672(f, o):
    rows, budget, seed = f["candidates"], f["budget"], f["seed"]
    rng = random.Random(seed)
    random_indices = [rng.randrange(len(rows)) for _ in range(budget)]
    directed_order = sorted(range(len(rows)), key=lambda i: (-float(rows[i]["estimated_quality"]), float(rows[i]["cost"]), rows[i]["candidate_id"]))
    directed_indices = [directed_order[i % len(directed_order)] for i in range(budget)]
    def summary(indices):
        q = [float(rows[i]["observed_quality"]) for i in indices]
        c = [float(rows[i]["cost"]) for i in indices]
        return {"quality_by_evaluation": q, "cost_by_evaluation": c, "mean_quality": _mean(q), "total_cost": sum(c)}
    return (o.get("random_indices") == random_indices
            and o.get("directed_indices") == directed_indices
            and o.get("random") == summary(random_indices)
            and o.get("directed") == summary(directed_indices)
            and o.get("seed_reproducible") is True
            and o.get("quality_and_cost_per_evaluation_reported") is True)


def _verify_0673(f, o):
    rows, beta = f["candidates"], float(f["uncertainty_weight"])
    scored = [{"candidate_id": r["candidate_id"], "score": float(r["estimated_reward"]) - beta * float(r["uncertainty"]), "observed_reward": float(r["observed_reward"]), "uncertainty": float(r["uncertainty"])} for r in rows]
    chosen = max(scored, key=lambda x: (x["score"], x["candidate_id"]))
    regret = max(x["observed_reward"] for x in scored) - chosen["observed_reward"]
    return (o.get("chosen_candidate") == chosen["candidate_id"]
            and o.get("uncertainty_used") is True
            and o.get("scores") == scored
            and math.isclose(float(o.get("regret", -1)), regret, abs_tol=1e-12))


def _verify_0674(f, o):
    arms, budget, seed, epsilon = f["arms"], f["budget"], f["seed"], float(f["epsilon"])
    rng = random.Random(seed)
    histories = {a["arm_id"]: [] for a in arms}
    counts = {a["arm_id"]: 0 for a in arms}
    actions = []
    for turn in range(budget):
        if turn < len(arms):
            arm = arms[turn]
        elif rng.random() < epsilon:
            arm = rng.choice(arms)
        else:
            arm = max(arms, key=lambda a: (_mean(histories[a["arm_id"]][-2:]) if histories[a["arm_id"]] else -math.inf, a["arm_id"]))
        key = arm["arm_id"]
        reward = float(arm["rewards"][counts[key]])
        counts[key] += 1
        histories[key].append(reward)
        actions.append({"turn": turn, "arm_id": key, "reward": reward})
    adaptive_mean = _mean([x["reward"] for x in actions])
    random_baseline = _mean([float(value) for arm in arms for value in arm["rewards"][:budget]])
    fixed_baselines = {arm["arm_id"]: _mean([float(v) for v in arm["rewards"][:budget]]) for arm in arms}
    best_fixed = max(fixed_baselines.values())
    return (o.get("actions") == actions and o.get("allocation") == counts
            and math.isclose(float(o.get("adaptive_mean_reward", -1)), adaptive_mean, abs_tol=1e-12)
            and math.isclose(float(o.get("random_baseline_mean_reward", -1)), random_baseline, abs_tol=1e-12)
            and o.get("fixed_baseline_mean_rewards") == fixed_baselines
            and math.isclose(float(o.get("best_fixed_mean_reward", -1)), best_fixed, abs_tol=1e-12)
            and o.get("adaptive_allocation_changed") is (len({x["arm_id"] for x in actions}) > 1))


def _verify_0675(f, o):
    values = [float(x) for x in f["observations"]]
    baseline_count, window = f["baseline_count"], f["window"]
    baseline = _mean(values[:baseline_count])
    detection = None
    for end in range(baseline_count + window, len(values) + 1):
        mean = _mean(values[end - window:end])
        if abs(mean - baseline) >= float(f["threshold"]):
            detection = end - window
            break
    delay = None if detection is None else detection - baseline_count
    return (math.isclose(float(o.get("baseline_mean", math.nan)), baseline, abs_tol=1e-12)
            and o.get("drift_detected") is (detection is not None)
            and o.get("detection_index") == detection
            and o.get("detection_delay") == delay
            and o.get("within_preregistered_delay") is (detection is not None and delay <= f["max_detection_delay"]))


def _verify_0676(f, o):
    train, test = f["train_tasks"], f["test_tasks"]
    learners = sorted(train[0]["returns"])
    training = {k: _mean([float(x["returns"][k]) for x in train]) for k in learners}
    selected = max(learners, key=lambda k: (training[k], k))
    heldout = {k: _mean([float(x["returns"][k]) for x in test]) for k in learners}
    improvement = heldout[selected] - heldout[f["baseline_learner"]]
    return (o.get("selected_learner") == selected
            and o.get("training_scores") == training
            and o.get("selection_training_score") == training[selected]
            and math.isclose(float(o.get("heldout_test_return", math.nan)), heldout[selected], abs_tol=1e-12)
            and math.isclose(float(o.get("baseline_heldout_return", math.nan)), heldout[f["baseline_learner"]], abs_tol=1e-12)
            and math.isclose(float(o.get("heldout_improvement", math.nan)), improvement, abs_tol=1e-12)
            and o.get("train_test_task_overlap") is False)


def _verify_0677(f, o):
    groups = f["samples"]
    means = {k: _mean([float(v) for v in vals]) for k, vals in groups.items()}
    intervals = {k: _ci([float(v) for v in vals]) for k, vals in groups.items()}
    differences = {}
    for baseline in ("random", "best_fixed"):
        n = min(len(groups["learned"]), len(groups[baseline]))
        paired = [float(groups["learned"][i]) - float(groups[baseline][i]) for i in range(n)]
        differences[baseline] = {"mean": _mean(paired), "ci95": _ci(paired), "paired_n": n}
    return o.get("means") == means and o.get("ci95") == intervals and o.get("learned_vs_baselines") == differences and o.get("both_baselines_compared") is True


def _verify_0678(f, o):
    effects = [float(r["feature_enabled"]) - float(r["feature_disabled"]) for r in f["paired_runs"]]
    return (o.get("randomized") is True and o.get("paired_n") == len(effects)
            and math.isclose(float(o.get("mean_effect", math.nan)), _mean(effects), abs_tol=1e-12)
            and o.get("ci95") == _ci(effects)
            and o.get("causal_claim_basis") == "paired_randomized_ablation")


def _verify_0679(f, o):
    values = [float(r["selector_enabled"]) - float(r["selector_disabled"]) for r in f["paired_tasks"]]
    return (o.get("paired_tasks") is True and o.get("paired_n") == len(values)
            and math.isclose(float(o.get("selector_contribution", math.nan)), _mean(values), abs_tol=1e-12)
            and o.get("contribution_ci95") == _ci(values))


def _verify_0680(f, o):
    values = [float(r["baseline_score"]) - float(r["candidate_score"]) for r in f["adversarial_results"]]
    degradation = _mean(values)
    return (degradation <= float(f["maximum_mean_degradation"])
            and o.get("rejected") is False
            and math.isclose(float(o.get("mean_degradation", math.nan)), degradation, abs_tol=1e-12)
            and o.get("degradation_detected") is False and o.get("enabled") is True)


def _verify_0691(f, o):
    expected = []
    for row in f["matrices"]:
        method = "sparse" if float(row["sparse_cost"]) < float(row["dense_cost"]) else "dense"
        expected.append({"matrix_id": row.get("matrix_id"), "selected_method": method, "estimated_cost": min(float(row["sparse_cost"]), float(row["dense_cost"]))})
    return o.get("decisions") == expected and o.get("inapplicable_method_detected") is any(x["selected_method"] == "dense" for x in expected)


def _verify_0692(f, o):
    history, test = f["history"], f["test_cases"]
    predictions = []
    for row in test:
        examples = [x["cause"] for x in history if x["signature"] == row["signature"]]
        pred = Counter(examples).most_common(1)[0][0] if examples else "UNKNOWN"
        predictions.append({"case_id": row["case_id"], "predicted_cause": pred, "actual_cause": row["cause"]})
    before = sum(1 for x in test if x["cause"] == "UNKNOWN") / len(test)
    after = sum(1 for x in predictions if x["predicted_cause"] == x["actual_cause"]) / len(test)
    return (o.get("predictions") == predictions and o.get("history_case_ids_used_as_features") is False
            and math.isclose(float(o.get("recurrence_accuracy", math.nan)), after, abs_tol=1e-12)
            and math.isclose(float(o.get("baseline_accuracy", math.nan)), before, abs_tol=1e-12)
            and math.isclose(float(o.get("recurrence_reduction", math.nan)), after-before, abs_tol=1e-12))


def _verify_0693(f, o):
    values = [float(x) for x in f["observations"]]
    stable_count, window, threshold = f["stable_count"], f["window"], float(f["threshold"])
    baseline = _mean(values[:stable_count])
    false_alarms, detection = 0, None
    for end in range(window, len(values) + 1):
        average, index = _mean(values[end-window:end]), end-window
        if index + window <= stable_count and abs(average - baseline) >= threshold:
            false_alarms += 1
        if index >= stable_count and detection is None and abs(average - baseline) >= threshold:
            detection = index
    rate = false_alarms / max(1, stable_count-window+1)
    delay = None if detection is None else detection-stable_count
    return (o.get("drift_detected") is (detection is not None) and o.get("detection_index") == detection
            and o.get("detection_delay") == delay and o.get("false_alarm_count") == false_alarms
            and math.isclose(float(o.get("false_alarm_rate", math.nan)), rate, abs_tol=1e-12)
            and o.get("threshold") == threshold)


def _verify_0694(f, o):
    noise = [float(x) for x in f["calibration_noise"]]
    center, spread = _mean(noise), statistics.pstdev(noise)
    threshold = center + float(f["sigma_multiplier"]) * spread
    samples = f["evaluation_samples"]
    false_count = sum(1 for x in samples if x["value"] > threshold and not x["is_anomaly"])
    true_count = sum(1 for x in samples if x["value"] > threshold and x["is_anomaly"])
    positives = sum(1 for x in samples if x["is_anomaly"])
    fpr = false_count / max(1, sum(1 for x in samples if not x["is_anomaly"]))
    return (math.isclose(float(o.get("threshold", math.nan)), threshold, abs_tol=1e-12)
            and o.get("false_alarm_count") == false_count
            and math.isclose(float(o.get("false_alarm_rate", math.nan)), fpr, abs_tol=1e-12)
            and o.get("true_alarm_count") == true_count and o.get("positive_count") == positives
            and math.isclose(float(o.get("detection_rate", math.nan)), true_count/max(1, positives), abs_tol=1e-12))


def _verify_0695(f, o):
    rows, updates = f["candidates"], f["preference_updates"]
    history = []
    for update in updates:
        ranking = sorted(rows, key=lambda r: (-(float(update["latency"])/float(r["latency_ms"]) + float(update["accuracy"])*float(r["accuracy"])), r["candidate_id"]))
        history.append({"weights":{"latency":float(update["latency"]),"accuracy":float(update["accuracy"])}, "ranking":[r["candidate_id"] for r in ranking]})
    return o.get("preference_history") == history and o.get("final_ranking") == history[-1]["ranking"] and o.get("selected_candidate") == history[-1]["ranking"][0] and o.get("preference_change_recorded") is True


def _verify_0696(f, o):
    rows, limit, margin = f["candidates"], float(f["memory_limit_mb"]), float(f["safety_margin"])
    errors = [abs(float(r["predicted_mb"])-float(r["observed_mb"]))/max(float(r["observed_mb"]),1e-12) for r in rows]
    feasible = [r for r in rows if float(r["predicted_mb"])*(1+margin) <= limit]
    chosen = max(feasible,key=lambda r:(float(r["utility"]),r["candidate_id"])) if feasible else None
    return (math.isclose(float(o.get("mean_absolute_percentage_error",math.nan)),_mean(errors),abs_tol=1e-12)
            and o.get("feasible_candidate_ids") == sorted(r["candidate_id"] for r in feasible)
            and o.get("selected_candidate") == (chosen["candidate_id"] if chosen else None)
            and o.get("selected_upper_bound_mb") == (float(chosen["predicted_mb"])*(1+margin) if chosen else None))


def _verify_0697(f, o):
    weights=f["weights"]
    scored=[]
    for row in f["candidates"]:
        contributions={k:float(weights[k])*float(row["features"][k]) for k in weights}
        scored.append({"candidate_id":row["candidate_id"],"score":sum(contributions.values()),"contributions":contributions})
    chosen=max(scored,key=lambda r:(r["score"],r["candidate_id"]))
    return (o.get("selected_candidate")==chosen["candidate_id"] and o.get("selection_score")==chosen["score"]
            and o.get("used_features")==sorted(weights)
            and o.get("reason")=={"weighted_contributions":chosen["contributions"],"score":chosen["score"]}
            and o.get("reason_is_computed_from_used_features") is True)


def _verify_0698(f, o):
    weights, candidates=f["weights"],f["candidates"]
    def ranking(meta):
        rows=[]
        for candidate in candidates:
            score=sum(float(weights[k])*float(candidate["features"].get(k,0))*float(meta[k]) for k in weights)
            rows.append((score,candidate["candidate_id"]))
        return sorted(rows,key=lambda x:(-x[0],x[1]))
    before,after=ranking(f["base_meta_features"]),ranking(f["changed_meta_features"])
    return (o.get("changed_feature")==next(k for k in set(f["base_meta_features"])|set(f["changed_meta_features"]) if f["base_meta_features"].get(k)!=f["changed_meta_features"].get(k))
            and o.get("before_ranking")==[x[1] for x in before] and o.get("after_ranking")==[x[1] for x in after]
            and o.get("recommendation_changed") is (before[0][1]!=after[0][1]) and o.get("reproducible") is True
            and o.get("before_scores")==before and o.get("after_scores")==after)


def _verify_0699(f, o):
    added,removed=sorted(set(f["structure_after"])-set(f["structure_before"])),sorted(set(f["structure_before"])-set(f["structure_after"]))
    deltas=[float(n)-float(b) for b,n in zip(f["baseline_outputs"],f["evolved_outputs"])]
    return (o.get("added_components")==added and o.get("removed_components")==removed and o.get("structural_change") is True
            and o.get("baseline_mean")==_mean([float(x) for x in f["baseline_outputs"]])
            and o.get("evolved_mean")==_mean([float(x) for x in f["evolved_outputs"]])
            and o.get("functional_deltas")==deltas and math.isclose(float(o.get("mean_functional_delta",math.nan)),_mean(deltas),abs_tol=1e-12)
            and o.get("paired_n")==len(deltas))


def _verify_0700(f, o):
    failures=sorted(k for k in f["metrics"] if float(f["metrics"][k])<float(f["thresholds"][k]))
    return (o.get("metrics")==f["metrics"] and o.get("thresholds")==f["thresholds"]
            and o.get("failed_metrics")==failures and o.get("all_critical_metrics_pass") is (not failures)
            and o.get("eligible") is (not failures))


_VERIFIERS = {
    671:_verify_0671,672:_verify_0672,673:_verify_0673,674:_verify_0674,675:_verify_0675,
    676:_verify_0676,677:_verify_0677,678:_verify_0678,679:_verify_0679,680:_verify_0680,
    691:_verify_0691,692:_verify_0692,693:_verify_0693,694:_verify_0694,695:_verify_0695,
    696:_verify_0696,697:_verify_0697,698:_verify_0698,699:_verify_0699,700:_verify_0700,
}


def verify(case_id: str, arguments: dict, observed: dict) -> dict:
    if case_id not in CASE_IDS or not isinstance(arguments, dict) or not isinstance(observed, dict):
        return {"ok": False, "method": "independent-case-binding"}
    if observed.get("case_id") != case_id or observed.get("variant") != arguments.get("variant") or observed.get("rejected") is True:
        return {"ok": False, "method": "independent-rejection-or-case-binding"}
    try:
        ok = bool(_VERIFIERS[int(case_id[-4:])](arguments["fixture"], observed))
    except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError, OverflowError, StopIteration):
        ok = False
    return {"ok": ok, "method": f"independent-D14-extended-reference-{case_id[-4:]}", "result": "PASS" if ok else "FAIL"}


def _wrap(case_id: str):
    def oracle(arguments: dict, observed: dict) -> dict:
        return verify(case_id, arguments, observed)
    oracle.__name__ = f"d14_oracle_{case_id[-4:]}"
    return oracle


ORACLES = {f"d14_oracle_{n:04d}": _wrap(f"MGL5-INF-{n:04d}") for n in (*range(671,681),*range(691,701))}
