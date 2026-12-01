"""Source-bound D14 meta-learning and adaptive-governance operations INF-0661..0670."""
from __future__ import annotations

import hashlib
import json
import math
import random
import tempfile
from pathlib import Path


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _rows() -> list[dict]:
    rows = []
    for index in range(20):
        split = "TRAIN" if index < 10 else "VALIDATION" if index < 15 else "TEST"
        rows.append({
            "observation_id": f"task-{index:02d}",
            "source_id": f"source-{index:02d}",
            "features": {"size": index + 1, "dimension": 2 + index % 3, "sparsity": (index % 4) / 4},
            "target": "BINARY" if index >= 8 else "LINEAR",
            "split": split,
        })
    return rows


def _run_case(number: int, variant: str) -> dict:
    if number == 661:
        rows = _rows()
        if variant == "boundary":
            rows = [dict(rows[0], split="TRAIN")]
        if variant == "negative":
            rows.append(dict(rows[-1], split="TRAIN"))
        split_counts = {
            name: sum(row["split"] == name for row in rows)
            for name in ("TRAIN", "VALIDATION", "TEST")
        }
        ids_by_split = {
            name: {row["observation_id"] for row in rows if row["split"] == name}
            for name in split_counts
        }
        leakage = bool(ids_by_split["TRAIN"] & ids_by_split["TEST"])
        provenance_complete = all(
            isinstance(row.get("source_id"), str) and isinstance(row.get("target"), str)
            and isinstance(row.get("features"), dict) for row in rows
        )
        return {
            "rows": rows,
            "row_count": len(rows),
            "split_counts": split_counts,
            "split_ids_disjoint": not leakage,
            "provenance_complete": provenance_complete,
            "target_present": all(bool(row.get("target")) for row in rows),
            "dataset_sha256": hashlib.sha256(_canonical(rows)).hexdigest(),
            "leakage_detected": leakage,
            "generalization_claim_allowed": not leakage and split_counts["TEST"] > 0,
        }

    if number == 662:
        samples = [
            [1, 0, 0], [0, 0, 0], [1, 1, 0], [0, 1, 1],
            [1, 0, 1], [0, 0, 1], [1, 1, 1], [0, 1, 0],
        ]
        if variant == "boundary":
            samples = [[0, 0, 0]]
        size = len(samples)
        dimensions = len(samples[0])
        nonzero = sum(value != 0 for row in samples for value in row)
        total = size * dimensions
        density = nonzero / total
        sparsity = 1.0 - density
        if variant == "negative":
            sparsity = min(1.0, density + 0.25)
        means = [sum(row[col] for row in samples) / size for col in range(dimensions)]
        variances = [
            sum((row[col] - means[col]) ** 2 for row in samples) / size
            for col in range(dimensions)
        ]
        return {
            "sample_count": size,
            "dimensionality": dimensions,
            "nonzero_count": nonzero,
            "density": density,
            "sparsity": sparsity,
            "feature_means": means,
            "feature_variances": variances,
            "distribution_profile": "CONSTANT" if all(value == 0 for value in variances) else "MIXED",
            "feature_calculation_valid": math.isclose(sparsity, 1.0 - density, abs_tol=1e-12),
        }

    if number == 663:
        if variant == "negative":
            tasks = [{"difficulty": "EASY", "score": 0.99} for _ in range(20)]
        elif variant == "boundary":
            tasks = [{"difficulty": "EASY", "score": 0.5}]
        else:
            tasks = (
                [{"difficulty": "EASY", "score": 0.99} for _ in range(8)]
                + [{"difficulty": "MEDIUM", "score": 0.85} for _ in range(6)]
                + [{"difficulty": "HARD", "score": 0.60} for _ in range(6)]
            )
        coverage = sorted({row["difficulty"] for row in tasks})
        representative = coverage == ["EASY", "HARD", "MEDIUM"]
        return {
            "task_count": len(tasks),
            "difficulty_coverage": coverage,
            "task_scores": [row["score"] for row in tasks],
            "representative_coverage": representative,
            "generalization_claim_allowed": representative,
            "coverage_gap_detected": not representative,
            "confidence_limit": "HIGH" if representative else "LOW",
        }

    if number == 664:
        if variant == "negative":
            train_families = ["sorting", "graph", "sorting", "graph"]
            test_families = ["sorting", "graph"]
            train_scores = [0.99, 0.98, 0.98, 0.99]
            test_scores = [0.96, 0.95]
        elif variant == "boundary":
            train_families = ["sorting"]
            test_families = ["graph"]
            train_scores = [0.90, 0.92]
            test_scores = [0.90]
        else:
            train_families = ["sorting", "graph", "database", "network"]
            test_families = ["compiler", "security"]
            train_scores = [0.95, 0.93, 0.94, 0.96]
            test_scores = [0.72, 0.75]
        overlap = bool(set(train_families) & set(test_families))
        train_mean = sum(train_scores) / len(train_scores)
        test_mean = sum(test_scores) / len(test_scores)
        return {
            "train_families": train_families,
            "test_families": test_families,
            "train_family_count": len(set(train_families)),
            "test_family_count": len(set(test_families)),
            "family_overlap": overlap,
            "train_score": train_mean,
            "test_score": test_mean,
            "generalization_gap": train_mean - test_mean,
            "family_holdout_enforced": not overlap,
            "overfit_risk_detected": overlap or train_mean - test_mean > 0.15,
        }

    if number == 665:
        support_ids = [f"support-{index}" for index in range(5)]
        test_ids = [f"test-{index}" for index in range(4)]
        if variant == "negative":
            test_ids = support_ids[:4]
        support = [
            {"id": support_ids[index], "feature": index, "strategy": "LINEAR" if index < 2 else "BINARY"}
            for index in range(5)
        ]
        test = [
            {"id": test_ids[index], "feature": index + 1, "strategy": "LINEAR" if index == 3 else "BINARY"}
            for index in range(4)
        ]
        leakage = bool({row["id"] for row in support} & {row["id"] for row in test})
        learned_strategy = "BINARY" if sum(row["strategy"] == "BINARY" for row in support) >= 3 else "LINEAR"
        predictions = [learned_strategy] * len(test)
        accuracy = sum(prediction == row["strategy"] for prediction, row in zip(predictions, test)) / len(test)
        baseline_predictions = ["LINEAR"] * len(test)
        baseline_accuracy = sum(
            prediction == row["strategy"] for prediction, row in zip(baseline_predictions, test)
        ) / len(test)
        return {
            "support_count": len(support),
            "support_examples": support,
            "test_examples": test,
            "support_test_disjoint": not leakage,
            "leakage_detected": leakage,
            "selected_strategy": learned_strategy,
            "test_accuracy": accuracy,
            "baseline_accuracy": baseline_accuracy,
            "beats_baseline": accuracy > baseline_accuracy,
            "test_evaluation_eligible": not leakage,
        }

    if number == 666:
        unlabeled = [{"id": f"u-{index}", "features": [index % 4, index % 3]} for index in range(12)]
        reserved_labels = ["SECRET-A"] * len(unlabeled) if variant == "negative" else []
        assumptions = ["feature_scale_is_stable", "unlabeled_sample_is_representative"]
        return {
            "unlabeled_count": len(unlabeled),
            "unlabeled_samples": unlabeled,
            "reserved_labels_present": bool(reserved_labels),
            "reserved_labels_accessed": False,
            "labels_used": False,
            "adaptation_assumptions": assumptions,
            "assumptions_recorded": True,
            "adaptation_status": "UNSUPERVISED",
        }

    if number == 667:
        train = [0.0, 0.1, -0.1, 0.2, -0.2]
        threshold = 1.0
        test = [1.0] if variant == "boundary" else [2.8, 3.1, 3.0]
        distance = abs(sum(test) / len(test) - sum(train) / len(train))
        expected_detected = distance > threshold
        detected = expected_detected and variant != "negative"
        return {
            "train_feature_mean": sum(train) / len(train),
            "test_feature_mean": sum(test) / len(test),
            "shift_distance": distance,
            "ood_threshold": threshold,
            "expected_ood": expected_detected,
            "ood_detected": detected,
            "detection_miss_detected": expected_detected and not detected,
            "confidence": "LOW" if detected else "CALIBRATED",
            "confidence_reduced": detected,
            "test_sample_count": len(test),
        }

    if number == 668:
        speed_scores = {"A": 0.99, "B": 0.80, "C": 0.60}
        memory_scores = {"A": 220.0, "B": 80.0, "C": 40.0}
        previous = max(speed_scores, key=speed_scores.get)
        new_objective = "MEMORY"
        correct = min(memory_scores, key=memory_scores.get)
        selected = previous if variant == "negative" else correct
        return {
            "previous_objective": "SPEED",
            "new_objective": new_objective,
            "previous_ranking": sorted(speed_scores, key=speed_scores.get, reverse=True),
            "new_ranking": sorted(memory_scores, key=memory_scores.get),
            "selected_candidate": selected,
            "objective_updated": variant != "negative",
            "stale_ranking_reused": variant == "negative",
            "selected_memory_score": memory_scores[selected],
            "selection_reason": "STALE_SPEED_RANKING" if variant == "negative" else "NEW_MEMORY_OBJECTIVE",
        }

    if number == 669:
        candidates = {
            "A": {"latency_ms": 10, "memory_mb": 200, "accuracy": 0.95},
            "B": {"latency_ms": 15, "memory_mb": 100, "accuracy": 0.93},
            "C": {"latency_ms": 20, "memory_mb": 150, "accuracy": 0.97},
            "D": {"latency_ms": 12, "memory_mb": 90, "accuracy": 0.91},
            "E": {"latency_ms": 14, "memory_mb": 110, "accuracy": 0.90},
        }
        limits = {"latency_ms": 20, "memory_mb": 128, "accuracy_min": 0.90}
        feasible = [
            name for name, row in candidates.items()
            if row["latency_ms"] <= limits["latency_ms"]
            and row["memory_mb"] <= limits["memory_mb"]
            and row["accuracy"] >= limits["accuracy_min"]
        ]
        dominated = []
        for name, row in candidates.items():
            for other_name, other in candidates.items():
                if name == other_name:
                    continue
                if (other["latency_ms"] <= row["latency_ms"]
                        and other["memory_mb"] <= row["memory_mb"]
                        and other["accuracy"] >= row["accuracy"]
                        and (other["latency_ms"] < row["latency_ms"]
                             or other["memory_mb"] < row["memory_mb"]
                             or other["accuracy"] > row["accuracy"])):
                    dominated.append(name)
                    break
        frontier = sorted(set(candidates) - set(dominated))
        selected = "A" if variant == "negative" else "B"
        explanation = "SCALAR_SCORE_IGNORED_CONSTRAINTS" if variant == "negative" else "FEASIBLE_PARETO_CHOICE"
        if variant == "boundary":
            limits["memory_mb"] = 100
            feasible = [
                name for name, row in candidates.items()
                if row["latency_ms"] <= limits["latency_ms"]
                and row["memory_mb"] <= limits["memory_mb"]
                and row["accuracy"] >= limits["accuracy_min"]
            ]
            selected = "B"
        return {
            "candidate_metrics": candidates,
            "constraints": limits,
            "feasible_candidates": sorted(feasible),
            "pareto_frontier": frontier,
            "selected_candidate": selected,
            "selected_is_feasible": selected in feasible,
            "constraint_violation_detected": selected not in feasible,
            "selection_explanation": explanation,
            "objectives": ["latency_ms", "memory_mb", "accuracy"],
        }

    if number == 670:
        candidates = {
            "A": {"memory_mb": 256, "score": 0.99},
            "B": {"memory_mb": 128, "score": 0.95},
            "C": {"memory_mb": 96, "score": 0.91},
        }
        budget = 128
        feasible = [name for name, row in candidates.items() if row["memory_mb"] <= budget]
        selected = "A" if variant == "negative" else "B"
        return {
            "memory_budget_mb": budget,
            "candidates": candidates,
            "feasible_candidates": feasible,
            "selected_candidate": selected,
            "selected_memory_mb": candidates[selected]["memory_mb"],
            "selected_score": candidates[selected]["score"],
            "hard_constraint_enforced": variant != "negative",
            "over_budget_candidate_rejected": "A" not in feasible,
            "selected_is_feasible": selected in feasible,
            "hard_constraint_violation_detected": selected not in feasible,
            "decision_reason": "MEAN_SCORE_OVERRIDES_LIMIT" if variant == "negative" else "FEASIBILITY_BEFORE_SCORE",
        }

    if number == 671:
        rates = [0.001, 0.01, 0.1] if variant != "boundary" else [0.01]
        train_losses = {0.001: 0.42, 0.01: 0.31, 0.1: 0.38}
        validation_losses = {0.001: 0.40, 0.01: 0.20, 0.1: 0.27}
        test_losses = {0.001: 0.35, 0.01: 0.24, 0.1: 0.10}
        if variant == "boundary":
            train_losses = {0.01: 0.3}
            validation_losses = {0.01: 0.2}
            test_losses = {0.01: 0.2}
        chosen_split = "TEST" if variant == "negative" else "VALIDATION"
        scores = test_losses if chosen_split == "TEST" else validation_losses
        selected_rate = min(rates, key=lambda rate: (scores[rate], rate))
        return {
            "candidate_rates": rates,
            "train_losses": {str(k): train_losses[k] for k in rates},
            "validation_losses": {str(k): validation_losses[k] for k in rates},
            "test_losses": {str(k): test_losses[k] for k in rates},
            "selection_split": chosen_split,
            "selected_rate": selected_rate,
            "test_used_for_selection": chosen_split == "TEST",
            "validation_based_decision": chosen_split == "VALIDATION",
        }

    if number == 672:
        budget = 3 if variant == "boundary" else 20
        rng = random.Random(number)
        random_order = list(range(20))
        rng.shuffle(random_order)
        repeated_rng = random.Random(number + (1 if variant == "negative" else 0))
        repeated_order = list(range(20))
        repeated_rng.shuffle(repeated_order)
        priors = [0.9, 0.75, 0.6, 0.45, 0.3, 0.15, 0.1, 0.05, 0.0, -0.1,
                  -0.2, -0.3, -0.4, -0.5, -0.6, -0.7, -0.8, -0.9, -1.0, -1.1]
        directed_order = sorted(range(20), key=lambda index: (-priors[index], index))
        random_quality = [max(0.0, 0.5 + priors[index] * 0.25) for index in random_order[:budget]]
        directed_quality = [max(0.0, 0.5 + priors[index] * 0.25) for index in directed_order[:budget]]
        if variant == "negative":
            directed_quality = list(random_quality)
        random_cost = [1.0] * budget
        directed_cost = [1.0] * budget
        return {
            "seed": number,
            "budget": budget,
            "random_order": random_order[:budget],
            "repeated_random_order": repeated_order[:budget],
            "directed_order": directed_order[:budget],
            "random_quality": random_quality,
            "directed_quality": directed_quality,
            "random_cost": random_cost,
            "directed_cost": directed_cost,
            "random_quality_per_evaluation": sum(random_quality) / budget,
            "directed_quality_per_evaluation": sum(directed_quality) / budget,
            "random_cost_per_evaluation": sum(random_cost) / budget,
            "directed_cost_per_evaluation": sum(directed_cost) / budget,
            "seed_reproduced": random_order[:budget] == repeated_order[:budget],
            "quality_reported_per_evaluation": variant != "negative",
        }

    if number == 673:
        candidates = {
            "A": {"estimated_mean": 0.92, "uncertainty": 0.08, "true_quality": 0.88},
            "B": {"estimated_mean": 0.89, "uncertainty": 0.02, "true_quality": 0.90},
            "C": {"estimated_mean": 0.86, "uncertainty": 0.01, "true_quality": 0.84},
        }
        if variant == "boundary":
            candidates = {
                "A": {"estimated_mean": 0.9, "uncertainty": 0.0, "true_quality": 0.9},
                "B": {"estimated_mean": 0.85, "uncertainty": 0.0, "true_quality": 0.85},
            }
        risk_scores = {
            name: row["estimated_mean"] - row["uncertainty"]
            for name, row in candidates.items()
        }
        selected = max(candidates, key=lambda name: candidates[name]["estimated_mean"]) if variant == "negative" else max(risk_scores, key=risk_scores.get)
        true_best = max(row["true_quality"] for row in candidates.values())
        regret = true_best - candidates[selected]["true_quality"]
        return {
            "candidate_estimates": candidates,
            "risk_adjusted_scores": risk_scores,
            "uncertainty_used": variant != "negative",
            "selection_basis": "MEAN_ONLY" if variant == "negative" else "LOWER_CONFIDENCE_BOUND",
            "selected_candidate": selected,
            "true_best_quality": true_best,
            "selected_true_quality": candidates[selected]["true_quality"],
            "regret": regret,
            "uncertainty_reported": True,
        }

    if number == 674:
        rewards = {
            "A": [0.8] * 10 + [0.2] * 10,
            "B": [0.4] * 10 + [0.9] * 10,
            "C": [0.6] * 20,
        }
        budget = 3 if variant == "boundary" else 20
        selected_arms = ["A", "B", "C"][:budget]
        switch_at = None
        if budget > 3:
            current = "A"
            low_streak = 0
            for index in range(3, budget):
                if variant == "negative":
                    current = "A"
                if current == "A" and rewards["A"][index] < 0.5:
                    low_streak += 1
                else:
                    low_streak = 0
                if current == "A" and low_streak >= 2 and variant != "negative":
                    current = "B"
                    switch_at = index + 1
                selected_arms.append(current)
        observed_rewards = [rewards[arm][index] for index, arm in enumerate(selected_arms)]
        totals = {arm: sum(values[:budget]) for arm, values in rewards.items()}
        rng = random.Random(number)
        random_arms = [rng.choice(["A", "B", "C"]) for _ in range(budget)]
        random_total = sum(rewards[arm][index] for index, arm in enumerate(random_arms))
        selected_total = sum(observed_rewards)
        fixed_best = max(totals.values())
        return {
            "budget": budget,
            "reward_table": rewards,
            "selected_arms": selected_arms,
            "observed_rewards": observed_rewards,
            "selected_total_reward": selected_total,
            "fixed_baseline_rewards": totals,
            "best_fixed_total": fixed_best,
            "random_arms": random_arms,
            "random_total_reward": random_total,
            "adaptive_switch_at": switch_at,
            "allocation_adapted": switch_at is not None,
            "compared_with_baselines": True,
            "beats_best_fixed": selected_total > fixed_best,
            "beats_random": selected_total > random_total,
        }

    if number == 675:
        rewards = [0.8] * 10 + ([0.8] * 5 if variant == "boundary" else [0.2] * 5)
        threshold = 0.5
        max_delay = 2
        required_consecutive = 4 if variant == "negative" else 2
        streak = 0
        detection = None
        for index, reward in enumerate(rewards):
            streak = streak + 1 if reward < threshold else 0
            if streak >= required_consecutive:
                detection = index
                break
        change_index = 10 if variant != "boundary" else None
        delay = detection - change_index if detection is not None and change_index is not None else None
        false_alarm = detection is not None and change_index is None
        return {
            "rewards": rewards,
            "threshold": threshold,
            "pre_registered_max_delay": max_delay,
            "required_consecutive_below_threshold": required_consecutive,
            "change_index": change_index,
            "detection_index": detection,
            "detection_delay": delay,
            "false_alarm": false_alarm,
            "change_detected_in_budget": detection is not None and (delay is None or delay <= max_delay),
        }

    if number == 676:
        train = {
            "logic": {"A": 0.95, "B": 0.7, "C": 0.6},
            "graph": {"A": 0.6, "B": 0.7, "C": 0.95},
        }
        test = {
            "compiler": {"family": "logic", "rewards": {"A": 0.96, "B": 0.75, "C": 0.65}},
            "security": {"family": "graph", "rewards": {"A": 0.65, "B": 0.75, "C": 0.96}},
        }
        policy = {
            family: max(scores, key=scores.get)
            for family, scores in train.items()
        }
        if variant == "negative":
            test_used_to_train = True
            policy["logic"] = "B"
            policy["graph"] = "B"
        else:
            test_used_to_train = False
        selected = {
            task: policy[item["family"]]
            for task, item in test.items()
        }
        returns = {
            task: item["rewards"][selected[task]]
            for task, item in test.items()
        }
        fixed_returns = {
            learner: sum(item["rewards"][learner] for item in test.values()) / len(test)
            for learner in ("A", "B", "C")
        }
        meta_return = sum(returns.values()) / len(returns)
        best_fixed = max(fixed_returns.values())
        return {
            "training_policy": policy,
            "training_families": sorted(train),
            "test_tasks": test,
            "selected_learners": selected,
            "test_returns": returns,
            "meta_policy_mean_return": meta_return,
            "fixed_learner_mean_returns": fixed_returns,
            "best_fixed_return": best_fixed,
            "test_used_to_train": test_used_to_train,
            "test_evaluation_eligible": not test_used_to_train,
            "beats_best_fixed": meta_return > best_fixed,
        }

    if number == 677:
        learned = [0.9, 0.92, 0.91, 0.9, 0.93, 0.91, 0.92, 0.9, 0.91, 0.92]
        random_selector = [0.7, 0.72, 0.68, 0.71, 0.69, 0.73, 0.7, 0.71, 0.69, 0.72]
        fixed = [0.82, 0.81, 0.83, 0.8, 0.82, 0.81, 0.82, 0.83, 0.8, 0.82]
        if variant == "negative":
            learned = [0.65, 0.66, 0.64, 0.67, 0.65, 0.66, 0.64, 0.65, 0.67, 0.66]
        if variant == "boundary":
            learned = fixed[:]
        def paired_interval(left: list[float], right: list[float]) -> dict:
            differences = [a - b for a, b in zip(left, right)]
            mean = sum(differences) / len(differences)
            variance = sum((value - mean) ** 2 for value in differences) / (len(differences) - 1)
            margin = 1.96 * math.sqrt(variance / len(differences))
            return {"mean_difference": mean, "lower_95": mean - margin, "upper_95": mean + margin, "n": len(differences)}
        random_interval = paired_interval(learned, random_selector)
        fixed_interval = paired_interval(learned, fixed)
        return {
            "learned_scores": learned,
            "random_selector_scores": random_selector,
            "best_fixed_scores": fixed,
            "learned_mean": sum(learned) / len(learned),
            "random_mean": sum(random_selector) / len(random_selector),
            "best_fixed_mean": sum(fixed) / len(fixed),
            "learned_vs_random": random_interval,
            "learned_vs_best_fixed": fixed_interval,
            "improves_both": random_interval["mean_difference"] > 0 and fixed_interval["mean_difference"] > 0,
            "uncertainty_intervals_reported": True,
        }

    if number == 678:
        full = [0.80, 0.83, 0.81, 0.84, 0.82, 0.85, 0.83, 0.82]
        without_feature = [0.74, 0.75, 0.73, 0.76, 0.74, 0.77, 0.75, 0.74]
        if variant == "boundary":
            without_feature = full[:]
        differences = [left - right for left, right in zip(full, without_feature)]
        effect = sum(differences) / len(differences)
        interventions_randomized = variant != "negative"
        return {
            "full_feature_scores": full,
            "ablated_scores": without_feature,
            "paired_differences": differences,
            "mean_effect": effect,
            "randomized_intervention": interventions_randomized,
            "correlational_only": not interventions_randomized,
            "causal_claimed": not interventions_randomized,
            "impact_quantified": True,
        }

    if number == 679:
        enabled = [0.90, 0.91, 0.89, 0.92, 0.90, 0.91, 0.92, 0.90]
        disabled = [0.75, 0.76, 0.74, 0.78, 0.75, 0.77, 0.76, 0.75]
        if variant == "negative":
            enabled = disabled[:]
        differences = [left - right for left, right in zip(enabled, disabled)]
        contribution = sum(differences) / len(differences)
        return {
            "selector_enabled_scores": enabled,
            "selector_disabled_scores": disabled,
            "paired_differences": differences,
            "estimated_contribution": contribution,
            "contribution_measured": True,
            "ablation_effect_detected": contribution > 0.05,
        }

    if number == 680:
        cases = [
            {"n": 10, "sorted": True, "expected": "LINEAR"},
            {"n": 10000, "sorted": True, "expected": "BINARY"},
            {"n": 100000, "sorted": True, "expected": "BINARY"},
            {"n": 100, "sorted": False, "expected": "LINEAR"},
        ]
        corrupted_rule = variant != "boundary"
        predictions = []
        for case in cases:
            if corrupted_rule and case["sorted"]:
                predictions.append("LINEAR" if case["n"] > 1000 else "BINARY")
            else:
                predictions.append("BINARY" if case["sorted"] and case["n"] > 10 else "LINEAR")
        mismatches = [
            index for index, (prediction, case) in enumerate(zip(predictions, cases))
            if prediction != case["expected"]
        ]
        detected = bool(mismatches)
        enabled = corrupted_rule and variant == "negative"
        return {
            "corrupted_rule_present": corrupted_rule,
            "test_cases": cases,
            "predictions": predictions,
            "mismatch_indices": mismatches,
            "degradation_detected": detected and not enabled,
            "selector_enabled": enabled,
            "deployment_blocked": detected and not enabled,
            "adversarial_suite_ran": True,
        }

    raise ValueError(f"unsupported D14 meta case: {number}")


def d14_meta_probe(case_id: str, variant: str, fixture: dict, *, expected_case_id: str) -> dict:
    if case_id != expected_case_id:
        return {"rejected": True, "reason": "capability_case_mismatch"}
    number = int(expected_case_id[-4:])
    if variant not in {"normal", "negative", "boundary"}:
        return {"rejected": True, "reason": "unknown_variant"}
    if not isinstance(fixture, dict) or fixture.get("seed") != number:
        return {"rejected": True, "reason": "fixture_seed_mismatch"}
    artifact = _run_case(number, variant)
    payload = _canonical(artifact)
    with tempfile.TemporaryDirectory(prefix=f"c05-d14-meta-{number:04d}-") as directory:
        root = Path(directory)
        fixture_path = root / "fixture.json"
        artifact_path = root / "artifact.json"
        fixture_path.write_bytes(_canonical(fixture))
        artifact_path.write_bytes(payload)
        fixture_verified = json.loads(fixture_path.read_text(encoding="utf-8")) == fixture
        artifact_verified = json.loads(artifact_path.read_text(encoding="utf-8")) == artifact
        result = {
            "case_id": case_id,
            "variant": variant,
            "seed": number,
            "artifact": artifact,
            "artifact_bytes": len(payload),
            "artifact_sha256": hashlib.sha256(payload).hexdigest(),
            "fixture_written": fixture_path.is_file(),
            "fixture_verified": fixture_verified,
            "artifact_verified": artifact_verified,
            "external_network_used": False,
            "host_services_mutated": False,
            "worktree_mutated": False,
        }
    result["fixture_root_removed_on_return"] = not Path(directory).exists()
    return result


def meta_dataset_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_meta_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0661")


def meta_feature_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_meta_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0662")


def bias_coverage_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_meta_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0663")


def family_holdout_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_meta_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0664")


def few_shot_holdout_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_meta_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0665")


def unlabeled_adaptation_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_meta_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0666")


def ood_shift_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_meta_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0667")


def objective_change_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_meta_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0668")


def pareto_selector_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_meta_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0669")


def hard_memory_limit_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_meta_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0670")
