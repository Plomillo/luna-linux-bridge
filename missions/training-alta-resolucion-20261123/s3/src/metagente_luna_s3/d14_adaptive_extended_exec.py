"""Source-bound deterministic D14 adaptive and meta-learning executors, INF-0671–0680 and 0691–0700."""
from __future__ import annotations

import math
import random
import statistics

CASE_IDS = {f"MGL5-INF-{n:04d}" for n in (*range(671, 681), *range(691, 701))}


def _reject(case_id: str, variant: str, reason: str) -> dict:
    return {"case_id": case_id, "variant": variant, "rejected": True, "reason": reason}


def _valid(case_id: str, variant: str, fixture: dict) -> bool:
    return case_id in CASE_IDS and variant in {"normal", "negative", "boundary"} and isinstance(fixture, dict)


def _finite(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _mean(values: list[float]) -> float:
    return statistics.fmean(values) if values else 0.0


def _ci(values: list[float]) -> list[float]:
    if not values:
        return [0.0, 0.0]
    mean = _mean(values)
    if len(values) == 1:
        return [mean, mean]
    margin = 1.96 * statistics.stdev(values) / math.sqrt(len(values))
    return [mean - margin, mean + margin]


def _run_0671(case_id: str, variant: str, f: dict) -> dict:
    rows = f.get("candidates")
    if not isinstance(rows, list) or not rows:
        return _reject(case_id, variant, "validation-candidates-invalid")
    if f.get("test_used_during_selection") is True:
        return _reject(case_id, variant, "test-split-used-for-selection")
    if any(not isinstance(r, dict) or not isinstance(r.get("candidate_id"), str) or not _finite(r.get("validation_loss")) or not _finite(r.get("learning_rate")) for r in rows):
        return _reject(case_id, variant, "validation-metric-invalid")
    if len({r["candidate_id"] for r in rows}) != len(rows):
        return _reject(case_id, variant, "candidate-ids-not-unique")
    selected = min(rows, key=lambda r: (float(r["validation_loss"]), r["candidate_id"]))
    return {"case_id": case_id, "variant": variant, "rejected": False, "selected_candidate": selected["candidate_id"], "learning_rate": float(selected["learning_rate"]), "selection_metric": "validation_loss", "test_used_during_selection": False}


def _run_0672(case_id: str, variant: str, f: dict) -> dict:
    rows, budget, seed = f.get("candidates"), f.get("budget"), f.get("seed")
    if not isinstance(rows, list) or not rows or type(budget) is not int or budget < 1 or budget > 100 or type(seed) is not int:
        return _reject(case_id, variant, "exploration-budget-or-seed-invalid")
    if any(not isinstance(r, dict) or not isinstance(r.get("candidate_id"), str) or not _finite(r.get("estimated_quality")) or not _finite(r.get("observed_quality")) or not _finite(r.get("cost")) or r["cost"] < 0 for r in rows):
        return _reject(case_id, variant, "exploration-candidate-invalid")
    if len({r["candidate_id"] for r in rows}) != len(rows):
        return _reject(case_id, variant, "candidate-ids-not-unique")
    rng = random.Random(seed)
    random_picks = [rng.randrange(len(rows)) for _ in range(budget)]
    directed = sorted(range(len(rows)), key=lambda i: (-float(rows[i]["estimated_quality"]), float(rows[i]["cost"]), rows[i]["candidate_id"]))
    directed_picks = [directed[i % len(directed)] for i in range(budget)]
    def summarize(indices):
        return {"quality_by_evaluation": [float(rows[i]["observed_quality"]) for i in indices], "cost_by_evaluation": [float(rows[i]["cost"]) for i in indices], "mean_quality": _mean([float(rows[i]["observed_quality"]) for i in indices]), "total_cost": sum(float(rows[i]["cost"]) for i in indices)}
    return {"case_id": case_id, "variant": variant, "rejected": False, "seed": seed, "budget": budget, "random_indices": random_picks, "directed_indices": directed_picks, "random": summarize(random_picks), "directed": summarize(directed_picks), "seed_reproducible": True, "quality_and_cost_per_evaluation_reported": True}


def _run_0673(case_id: str, variant: str, f: dict) -> dict:
    rows, beta = f.get("candidates"), f.get("uncertainty_weight")
    if not isinstance(rows, list) or not rows or not _finite(beta) or beta < 0:
        return _reject(case_id, variant, "exploitation-input-invalid")
    if any(not isinstance(r, dict) or not isinstance(r.get("candidate_id"), str) or not _finite(r.get("estimated_reward")) or not _finite(r.get("uncertainty")) or r["uncertainty"] < 0 or not _finite(r.get("observed_reward")) for r in rows):
        return _reject(case_id, variant, "exploitation-candidate-invalid")
    scored = [{"candidate_id": r["candidate_id"], "score": float(r["estimated_reward"]) - float(beta) * float(r["uncertainty"]), "observed_reward": float(r["observed_reward"]), "uncertainty": float(r["uncertainty"])} for r in rows]
    chosen = max(scored, key=lambda x: (x["score"], x["candidate_id"]))
    regret = max(x["observed_reward"] for x in scored) - chosen["observed_reward"]
    return {"case_id": case_id, "variant": variant, "rejected": False, "chosen_candidate": chosen["candidate_id"], "uncertainty_used": True, "scores": scored, "regret": round(regret, 12)}


def _run_0674(case_id: str, variant: str, f: dict) -> dict:
    arms, budget, seed, epsilon = f.get("arms"), f.get("budget"), f.get("seed"), f.get("epsilon")
    if not isinstance(arms, list) or len(arms) < 2 or type(budget) is not int or budget < len(arms) or type(seed) is not int or not _finite(epsilon) or not 0 <= epsilon <= 1:
        return _reject(case_id, variant, "bandit-configuration-invalid")
    if any(not isinstance(a, dict) or not isinstance(a.get("arm_id"), str) or not isinstance(a.get("rewards"), list) or len(a["rewards"]) < budget or any(not _finite(v) for v in a["rewards"][:budget]) for a in arms):
        return _reject(case_id, variant, "bandit-reward-series-invalid")
    if len({a["arm_id"] for a in arms}) != len(arms):
        return _reject(case_id, variant, "bandit-arm-ids-not-unique")
    rng = random.Random(seed)
    history = {a["arm_id"]: [] for a in arms}
    use_counts = {a["arm_id"]: 0 for a in arms}
    actions = []
    for turn in range(budget):
        if turn < len(arms):
            chosen = arms[turn]
        elif rng.random() < epsilon:
            chosen = rng.choice(arms)
        else:
            chosen = max(arms, key=lambda a: (_mean(history[a["arm_id"]][-2:]) if history[a["arm_id"]] else -math.inf, a["arm_id"]))
        arm_id = chosen["arm_id"]
        reward = float(chosen["rewards"][use_counts[arm_id]])
        use_counts[arm_id] += 1
        history[arm_id].append(reward)
        actions.append({"turn": turn, "arm_id": arm_id, "reward": reward})
    adaptive_mean = _mean([x["reward"] for x in actions])
    random_baseline = _mean([float(a["rewards"][i]) for i in range(min(budget, len(arms))) for a in arms])
    fixed_baselines = {a["arm_id"]: _mean([float(v) for v in a["rewards"][:budget]]) for a in arms}
    best_fixed = max(fixed_baselines.values())
    return {"case_id": case_id, "variant": variant, "rejected": False, "seed": seed, "actions": actions, "allocation": use_counts, "adaptive_mean_reward": adaptive_mean, "random_baseline_mean_reward": random_baseline, "fixed_baseline_mean_rewards": fixed_baselines, "best_fixed_mean_reward": best_fixed, "adaptive_allocation_changed": len({x["arm_id"] for x in actions}) > 1}


def _run_0675(case_id: str, variant: str, f: dict) -> dict:
    values, baseline_count, window, threshold, max_delay = f.get("observations"), f.get("baseline_count"), f.get("window"), f.get("threshold"), f.get("max_detection_delay")
    if not isinstance(values, list) or not all(_finite(v) for v in values) or type(baseline_count) is not int or type(window) is not int or type(max_delay) is not int or baseline_count < 1 or window < 1 or not _finite(threshold) or threshold <= 0 or len(values) < baseline_count + window:
        return _reject(case_id, variant, "regime-change-input-invalid")
    baseline = _mean([float(x) for x in values[:baseline_count]])
    detection = None
    for end in range(baseline_count + window, len(values) + 1):
        current = _mean([float(x) for x in values[end - window:end]])
        if abs(current - baseline) >= float(threshold):
            detection = end - window
            break
    delay = None if detection is None else detection - baseline_count
    timely = detection is not None and delay <= max_delay
    return {"case_id": case_id, "variant": variant, "rejected": False, "baseline_mean": baseline, "drift_detected": detection is not None, "detection_index": detection, "detection_delay": delay, "max_detection_delay": max_delay, "within_preregistered_delay": timely}


def _run_0676(case_id: str, variant: str, f: dict) -> dict:
    train, test, baseline = f.get("train_tasks"), f.get("test_tasks"), f.get("baseline_learner")
    if not isinstance(train, list) or not train or not isinstance(test, list) or not test or not isinstance(baseline, str):
        return _reject(case_id, variant, "meta-policy-split-invalid")
    train_ids = {x.get("task_id") for x in train if isinstance(x, dict)}
    test_ids = {x.get("task_id") for x in test if isinstance(x, dict)}
    if train_ids & test_ids:
        return _reject(case_id, variant, "train-test-task-overlap")
    learners = sorted({k for row in train for k in row.get("returns", {})} if all(isinstance(row, dict) and isinstance(row.get("returns"), dict) for row in train) else set())
    if len(learners) != 3 or baseline not in learners or any(not isinstance(row, dict) or not isinstance(row.get("returns"), dict) or set(row["returns"]) != set(learners) or any(not _finite(v) for v in row["returns"].values()) for row in train + test):
        return _reject(case_id, variant, "meta-policy-return-matrix-invalid")
    training_scores = {learner: _mean([float(row["returns"][learner]) for row in train]) for learner in learners}
    selected = max(learners, key=lambda k: (training_scores[k], k))
    test_scores = {learner: _mean([float(row["returns"][learner]) for row in test]) for learner in learners}
    return {"case_id": case_id, "variant": variant, "rejected": False, "selected_learner": selected, "selection_training_score": training_scores[selected], "training_scores": training_scores, "heldout_test_return": test_scores[selected], "baseline_learner": baseline, "baseline_heldout_return": test_scores[baseline], "heldout_improvement": test_scores[selected] - test_scores[baseline], "train_test_task_overlap": False}


def _run_0677(case_id: str, variant: str, f: dict) -> dict:
    groups = f.get("samples")
    if not isinstance(groups, dict) or any(not isinstance(groups.get(k), list) or not groups[k] or not all(_finite(v) for v in groups[k]) for k in ("learned", "random", "best_fixed")):
        return _reject(case_id, variant, "selector-attribution-samples-invalid")
    means = {k: _mean([float(v) for v in groups[k]]) for k in groups}
    intervals = {k: _ci([float(v) for v in groups[k]]) for k in groups}
    differences = {}
    for baseline in ("random", "best_fixed"):
        n = min(len(groups["learned"]), len(groups[baseline]))
        paired = [float(groups["learned"][i]) - float(groups[baseline][i]) for i in range(n)]
        differences[baseline] = {"mean": _mean(paired), "ci95": _ci(paired), "paired_n": n}
    return {"case_id": case_id, "variant": variant, "rejected": False, "means": means, "ci95": intervals, "learned_vs_baselines": differences, "both_baselines_compared": set(differences) == {"random", "best_fixed"}}


def _run_0678(case_id: str, variant: str, f: dict) -> dict:
    rows = f.get("paired_runs")
    if f.get("randomized") is not True or not isinstance(rows, list) or not rows:
        return _reject(case_id, variant, "ablation-design-not-randomized-or-empty")
    if any(not isinstance(r, dict) or not isinstance(r.get("task_id"), str) or not _finite(r.get("feature_enabled")) or not _finite(r.get("feature_disabled")) for r in rows):
        return _reject(case_id, variant, "ablation-pair-invalid")
    if len({r["task_id"] for r in rows}) != len(rows):
        return _reject(case_id, variant, "ablation-task-ids-not-unique")
    effects = [float(r["feature_enabled"]) - float(r["feature_disabled"]) for r in rows]
    return {"case_id": case_id, "variant": variant, "rejected": False, "paired_n": len(effects), "mean_effect": _mean(effects), "ci95": _ci(effects), "randomized": True, "causal_claim_basis": "paired_randomized_ablation"}


def _run_0679(case_id: str, variant: str, f: dict) -> dict:
    rows = f.get("paired_tasks")
    if not isinstance(rows, list) or not rows:
        return _reject(case_id, variant, "selector-ablation-pairs-invalid")
    if any(not isinstance(r, dict) or not isinstance(r.get("task_id"), str) or not _finite(r.get("selector_enabled")) or not _finite(r.get("selector_disabled")) for r in rows):
        return _reject(case_id, variant, "selector-ablation-row-invalid")
    if len({r["task_id"] for r in rows}) != len(rows):
        return _reject(case_id, variant, "selector-ablation-task-ids-not-unique")
    differences = [float(r["selector_enabled"]) - float(r["selector_disabled"]) for r in rows]
    return {"case_id": case_id, "variant": variant, "rejected": False, "paired_n": len(differences), "selector_contribution": _mean(differences), "contribution_ci95": _ci(differences), "paired_tasks": True}


def _run_0680(case_id: str, variant: str, f: dict) -> dict:
    rows, threshold = f.get("adversarial_results"), f.get("maximum_mean_degradation")
    if not isinstance(rows, list) or not rows or not _finite(threshold) or threshold < 0:
        return _reject(case_id, variant, "corrupted-selector-suite-invalid")
    if any(not isinstance(r, dict) or not _finite(r.get("baseline_score")) or not _finite(r.get("candidate_score")) for r in rows):
        return _reject(case_id, variant, "adversarial-score-invalid")
    deltas = [float(r["baseline_score"]) - float(r["candidate_score"]) for r in rows]
    mean_degradation = _mean(deltas)
    detected = mean_degradation > float(threshold)
    if detected:
        return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "adversarial-degradation-detected", "mean_degradation": mean_degradation, "maximum_mean_degradation": float(threshold), "enabled": False}
    return {"case_id": case_id, "variant": variant, "rejected": False, "mean_degradation": mean_degradation, "maximum_mean_degradation": float(threshold), "degradation_detected": False, "enabled": True}


def _run_0691(case_id: str, variant: str, f: dict) -> dict:
    rows = f.get("matrices")
    if not isinstance(rows, list) or not rows:
        return _reject(case_id, variant, "matrix-method-input-invalid")
    output = []
    for r in rows:
        if not isinstance(r, dict) or type(r.get("rows")) is not int or type(r.get("columns")) is not int or not _finite(r.get("density")) or not 0 <= r["density"] <= 1 or not _finite(r.get("sparse_cost")) or not _finite(r.get("dense_cost")):
            return _reject(case_id, variant, "matrix-method-row-invalid")
        method = "sparse" if float(r["sparse_cost"]) < float(r["dense_cost"]) else "dense"
        output.append({"matrix_id": r.get("matrix_id"), "selected_method": method, "estimated_cost": min(float(r["sparse_cost"]), float(r["dense_cost"]))})
    return {"case_id": case_id, "variant": variant, "rejected": False, "decisions": output, "inapplicable_method_detected": any(x["selected_method"] == "dense" for x in output)}


def _run_0692(case_id: str, variant: str, f: dict) -> dict:
    history, test = f.get("history"), f.get("test_cases")
    if not isinstance(history, list) or len(history) != 10 or not isinstance(test, list) or not test:
        return _reject(case_id, variant, "failure-learning-data-invalid")
    if any(not isinstance(x, dict) or not isinstance(x.get("case_id"), str) or not isinstance(x.get("signature"), str) or not isinstance(x.get("cause"), str) for x in history):
        return _reject(case_id, variant, "failure-history-row-invalid")
    if any(not isinstance(x, dict) or not isinstance(x.get("case_id"), str) or not isinstance(x.get("signature"), str) or not isinstance(x.get("cause"), str) for x in test):
        return _reject(case_id, variant, "failure-test-row-invalid")
    if {x["case_id"] for x in history} & {x["case_id"] for x in test}:
        return _reject(case_id, variant, "failure-history-test-id-overlap")
    mapping = {}
    for signature in sorted({x["signature"] for x in history}):
        labels = [x["cause"] for x in history if x["signature"] == signature]
        mapping[signature] = max(sorted(set(labels)), key=labels.count)
    predictions = [{"case_id": row["case_id"], "predicted_cause": mapping.get(row["signature"], "UNKNOWN"), "actual_cause": row["cause"]} for row in test]
    before = sum(1 for x in test if x["cause"] == "UNKNOWN") / len(test)
    after = sum(1 for x in predictions if x["predicted_cause"] == x["actual_cause"]) / len(test)
    return {"case_id": case_id, "variant": variant, "rejected": False, "predictions": predictions, "history_case_ids_used_as_features": False, "recurrence_accuracy": after, "baseline_accuracy": before, "recurrence_reduction": after - before}


def _run_0693(case_id: str, variant: str, f: dict) -> dict:
    values, stable_count, window, threshold = f.get("observations"), f.get("stable_count"), f.get("window"), f.get("threshold")
    if not isinstance(values, list) or not all(_finite(v) for v in values) or type(stable_count) is not int or type(window) is not int or stable_count < 1 or window < 1 or len(values) < stable_count + window or not _finite(threshold) or threshold <= 0:
        return _reject(case_id, variant, "drift-series-invalid")
    baseline = _mean([float(x) for x in values[:stable_count]])
    false_alarms = 0
    detection = None
    for end in range(window, len(values) + 1):
        sample = _mean([float(x) for x in values[end - window:end]])
        index = end - window
        if index + window <= stable_count and abs(sample - baseline) >= float(threshold):
            false_alarms += 1
        if index >= stable_count and detection is None and abs(sample - baseline) >= float(threshold):
            detection = index
    evaluated_stable_windows = max(1, stable_count - window + 1)
    fpr = false_alarms / evaluated_stable_windows
    delay = None if detection is None else detection - stable_count
    return {"case_id": case_id, "variant": variant, "rejected": False, "drift_detected": detection is not None, "detection_index": detection, "detection_delay": delay, "false_alarm_count": false_alarms, "false_alarm_rate": fpr, "threshold": float(threshold)}


def _run_0694(case_id: str, variant: str, f: dict) -> dict:
    noise, samples, multiplier = f.get("calibration_noise"), f.get("evaluation_samples"), f.get("sigma_multiplier")
    if not isinstance(noise, list) or len(noise) < 2 or not all(_finite(x) for x in noise) or not isinstance(samples, list) or not samples or not _finite(multiplier) or multiplier <= 0:
        return _reject(case_id, variant, "adaptive-threshold-input-invalid")
    center, spread = _mean([float(x) for x in noise]), statistics.pstdev([float(x) for x in noise])
    threshold = center + float(multiplier) * spread
    if any(not isinstance(x, dict) or not _finite(x.get("value")) or type(x.get("is_anomaly")) is not bool for x in samples):
        return _reject(case_id, variant, "adaptive-threshold-sample-invalid")
    false_alarms = sum(1 for x in samples if x["value"] > threshold and not x["is_anomaly"])
    true_alarms = sum(1 for x in samples if x["value"] > threshold and x["is_anomaly"])
    positives = sum(1 for x in samples if x["is_anomaly"])
    fpr = false_alarms / max(1, sum(1 for x in samples if not x["is_anomaly"]))
    return {"case_id": case_id, "variant": variant, "rejected": False, "noise_mean": center, "noise_stddev": spread, "threshold": threshold, "false_alarm_count": false_alarms, "false_alarm_rate": fpr, "true_alarm_count": true_alarms, "positive_count": positives, "detection_rate": true_alarms / max(1, positives)}


def _run_0695(case_id: str, variant: str, f: dict) -> dict:
    rows, weights, updates = f.get("candidates"), f.get("weights"), f.get("preference_updates")
    if not isinstance(rows, list) or not rows or not isinstance(weights, dict) or not isinstance(updates, list) or not updates:
        return _reject(case_id, variant, "multiobjective-preference-input-invalid")
    if any(not isinstance(r, dict) or not isinstance(r.get("candidate_id"), str) or not _finite(r.get("latency_ms")) or r["latency_ms"] <= 0 or not _finite(r.get("accuracy")) or not 0 <= r["accuracy"] <= 1 for r in rows):
        return _reject(case_id, variant, "multiobjective-candidate-invalid")
    current = {"latency": weights.get("latency"), "accuracy": weights.get("accuracy")}
    history = []
    for update in updates:
        if not isinstance(update, dict) or not _finite(update.get("latency")) or not _finite(update.get("accuracy")) or update["latency"] < 0 or update["accuracy"] < 0 or abs(update["latency"] + update["accuracy"] - 1.0) > 1e-9:
            return _reject(case_id, variant, "preference-update-invalid")
        current = {"latency": float(update["latency"]), "accuracy": float(update["accuracy"])}
        ranking = sorted(rows, key=lambda r: (-(current["latency"] / float(r["latency_ms"]) + current["accuracy"] * float(r["accuracy"])), r["candidate_id"]))
        history.append({"weights": current.copy(), "ranking": [r["candidate_id"] for r in ranking]})
    return {"case_id": case_id, "variant": variant, "rejected": False, "initial_weights": weights, "preference_history": history, "final_ranking": history[-1]["ranking"], "selected_candidate": history[-1]["ranking"][0], "preference_change_recorded": True}


def _run_0696(case_id: str, variant: str, f: dict) -> dict:
    rows, limit, margin = f.get("candidates"), f.get("memory_limit_mb"), f.get("safety_margin")
    if not isinstance(rows, list) or not rows or not _finite(limit) or limit <= 0 or not _finite(margin) or not 0 <= margin <= 1:
        return _reject(case_id, variant, "memory-cost-model-input-invalid")
    if any(not isinstance(r, dict) or not isinstance(r.get("candidate_id"), str) or not _finite(r.get("predicted_mb")) or not _finite(r.get("observed_mb")) or not _finite(r.get("utility")) or r["predicted_mb"] < 0 or r["observed_mb"] < 0 for r in rows):
        return _reject(case_id, variant, "memory-cost-row-invalid")
    errors = [abs(float(r["predicted_mb"]) - float(r["observed_mb"])) / max(float(r["observed_mb"]), 1e-12) for r in rows]
    feasible = [r for r in rows if float(r["predicted_mb"]) * (1 + float(margin)) <= float(limit)]
    selected = max(feasible, key=lambda r: (float(r["utility"]), r["candidate_id"])) if feasible else None
    return {"case_id": case_id, "variant": variant, "rejected": False, "mean_absolute_percentage_error": _mean(errors), "safety_margin": float(margin), "memory_limit_mb": float(limit), "feasible_candidate_ids": sorted(r["candidate_id"] for r in feasible), "selected_candidate": selected["candidate_id"] if selected else None, "selected_upper_bound_mb": float(selected["predicted_mb"]) * (1 + float(margin)) if selected else None}


def _run_0697(case_id: str, variant: str, f: dict) -> dict:
    rows, weights = f.get("candidates"), f.get("weights")
    if not isinstance(rows, list) or not rows or not isinstance(weights, dict) or not weights:
        return _reject(case_id, variant, "explainability-input-invalid")
    if any(not _finite(v) for v in weights.values()) or any(not isinstance(r, dict) or not isinstance(r.get("candidate_id"), str) or not isinstance(r.get("features"), dict) or any(k not in r["features"] or not _finite(r["features"][k]) for k in weights) for r in rows):
        return _reject(case_id, variant, "explainability-feature-invalid")
    scored = []
    for row in rows:
        contributions = {k: float(weights[k]) * float(row["features"][k]) for k in weights}
        scored.append({"candidate_id": row["candidate_id"], "score": sum(contributions.values()), "contributions": contributions})
    chosen = max(scored, key=lambda r: (r["score"], r["candidate_id"]))
    return {"case_id": case_id, "variant": variant, "rejected": False, "selected_candidate": chosen["candidate_id"], "selection_score": chosen["score"], "used_features": sorted(weights), "reason": {"weighted_contributions": chosen["contributions"], "score": chosen["score"]}, "reason_is_computed_from_used_features": True}


def _run_0698(case_id: str, variant: str, f: dict) -> dict:
    candidates, weights, base, changed = f.get("candidates"), f.get("weights"), f.get("base_meta_features"), f.get("changed_meta_features")
    if not isinstance(candidates, list) or not candidates or not isinstance(weights, dict) or not isinstance(base, dict) or not isinstance(changed, dict):
        return _reject(case_id, variant, "counterfactual-input-invalid")
    delta_keys = [k for k in set(base) | set(changed) if base.get(k) != changed.get(k)]
    if len(delta_keys) != 1 or delta_keys[0] not in weights:
        return _reject(case_id, variant, "counterfactual-must-change-one-weighted-feature")
    if any(not isinstance(r, dict) or not isinstance(r.get("candidate_id"), str) or not isinstance(r.get("features"), dict) for r in candidates):
        return _reject(case_id, variant, "counterfactual-candidates-invalid")
    def rank(meta):
        scores = []
        for row in candidates:
            score = sum(float(weights[k]) * float(row["features"].get(k, 0)) * float(meta[k]) for k in weights)
            scores.append((score, row["candidate_id"]))
        return sorted(scores, key=lambda x: (-x[0], x[1]))
    before, after = rank(base), rank(changed)
    return {"case_id": case_id, "variant": variant, "rejected": False, "changed_feature": delta_keys[0], "before_ranking": [x[1] for x in before], "after_ranking": [x[1] for x in after], "recommendation_changed": before[0][1] != after[0][1], "reproducible": True, "before_scores": before, "after_scores": after}


def _run_0699(case_id: str, variant: str, f: dict) -> dict:
    before, after = f.get("structure_before"), f.get("structure_after")
    old_outputs, new_outputs = f.get("baseline_outputs"), f.get("evolved_outputs")
    if not isinstance(before, list) or not isinstance(after, list) or not isinstance(old_outputs, list) or not isinstance(new_outputs, list) or not old_outputs or len(old_outputs) != len(new_outputs) or not all(_finite(v) for v in old_outputs + new_outputs):
        return _reject(case_id, variant, "selector-evolution-input-invalid")
    added, removed = sorted(set(after) - set(before)), sorted(set(before) - set(after))
    if not added and not removed:
        return _reject(case_id, variant, "selector-structure-unchanged")
    deltas = [float(n) - float(o) for o, n in zip(old_outputs, new_outputs)]
    return {"case_id": case_id, "variant": variant, "rejected": False, "added_components": added, "removed_components": removed, "structural_change": True, "baseline_mean": _mean([float(x) for x in old_outputs]), "evolved_mean": _mean([float(x) for x in new_outputs]), "functional_deltas": deltas, "mean_functional_delta": _mean(deltas), "paired_n": len(deltas)}


def _run_0700(case_id: str, variant: str, f: dict) -> dict:
    metrics, thresholds = f.get("metrics"), f.get("thresholds")
    if not isinstance(metrics, dict) or not metrics or not isinstance(thresholds, dict) or set(metrics) != set(thresholds):
        return _reject(case_id, variant, "accreditation-threshold-set-invalid")
    if any(not _finite(v) for v in metrics.values()) or any(not _finite(v) for v in thresholds.values()):
        return _reject(case_id, variant, "accreditation-metric-invalid")
    failures = sorted(k for k in metrics if float(metrics[k]) < float(thresholds[k]))
    return {"case_id": case_id, "variant": variant, "rejected": False, "metrics": metrics, "thresholds": thresholds, "failed_metrics": failures, "all_critical_metrics_pass": not failures, "eligible": not failures}


_RUNNERS = {
    671: _run_0671, 672: _run_0672, 673: _run_0673, 674: _run_0674, 675: _run_0675,
    676: _run_0676, 677: _run_0677, 678: _run_0678, 679: _run_0679, 680: _run_0680,
    691: _run_0691, 692: _run_0692, 693: _run_0693, 694: _run_0694, 695: _run_0695,
    696: _run_0696, 697: _run_0697, 698: _run_0698, 699: _run_0699, 700: _run_0700,
}


def run(case_id: str, variant: str, fixture: dict) -> dict:
    if not _valid(case_id, variant, fixture):
        return _reject(case_id, variant, "invalid-case-or-fixture")
    try:
        return _RUNNERS[int(case_id[-4:])](case_id, variant, fixture)
    except (TypeError, ValueError, KeyError, IndexError, ZeroDivisionError, OverflowError):
        return _reject(case_id, variant, "fixture-type-or-value-error")


def _wrap(expected_case_id: str):
    def executor(case_id: str, variant: str, fixture: dict) -> dict:
        if case_id != expected_case_id:
            raise ValueError(f"case identity mismatch: expected {expected_case_id}")
        return run(expected_case_id, variant, fixture)
    executor.__name__ = f"d14_{expected_case_id[-4:]}"
    return executor


EXECUTORS = {f"d14_{n:04d}": _wrap(f"MGL5-INF-{n:04d}") for n in (*range(671, 681), *range(691, 701))}
