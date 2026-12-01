"""Independent oracle for D14 meta-learning cases INF-0661..0670."""
from __future__ import annotations

import hashlib
import json
import math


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


def d14_meta_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not case_id.startswith("MGL5-INF-"):
        return {"ok": False, "method": "source identifier binding"}
    try:
        number = int(case_id[-4:])
    except ValueError:
        return {"ok": False, "method": "source identifier parsing"}
    if (not 661 <= number <= 680 or variant not in {"normal", "negative", "boundary"}
            or not isinstance(fixture, dict) or fixture.get("seed") != number
            or observed.get("case_id") != case_id or observed.get("variant") != variant
            or observed.get("seed") != number):
        return {"ok": False, "method": "case, variant and fixture binding"}
    if (observed.get("fixture_written") is not True
            or observed.get("fixture_verified") is not True
            or observed.get("artifact_verified") is not True
            or observed.get("fixture_root_removed_on_return") is not True
            or observed.get("external_network_used") is not False
            or observed.get("host_services_mutated") is not False
            or observed.get("worktree_mutated") is not False):
        return {"ok": False, "method": "fixture lifecycle and side-effect isolation"}
    artifact = observed.get("artifact")
    if not isinstance(artifact, dict):
        return {"ok": False, "method": "artifact schema"}
    encoded = _canonical(artifact)
    if (observed.get("artifact_bytes") != len(encoded)
            or observed.get("artifact_sha256") != hashlib.sha256(encoded).hexdigest()):
        return {"ok": False, "method": "artifact digest recomputation"}

    ok = False
    if number == 661:
        expected_rows = _rows()
        if variant == "boundary":
            expected_rows = [dict(expected_rows[0], split="TRAIN")]
        elif variant == "negative":
            expected_rows.append(dict(expected_rows[-1], split="TRAIN"))
        counts = {
            name: sum(row["split"] == name for row in expected_rows)
            for name in ("TRAIN", "VALIDATION", "TEST")
        }
        ids = {
            name: {row["observation_id"] for row in expected_rows if row["split"] == name}
            for name in counts
        }
        leakage = bool(ids["TRAIN"] & ids["TEST"])
        ok = (
            artifact.get("rows") == expected_rows
            and artifact.get("row_count") == len(expected_rows)
            and artifact.get("split_counts") == counts
            and artifact.get("split_ids_disjoint") is (not leakage)
            and artifact.get("provenance_complete") is True
            and artifact.get("target_present") is True
            and artifact.get("dataset_sha256") == hashlib.sha256(_canonical(expected_rows)).hexdigest()
            and artifact.get("leakage_detected") is leakage
            and artifact.get("generalization_claim_allowed") is (not leakage and counts["TEST"] > 0)
        )
    elif number == 662:
        samples = [
            [1, 0, 0], [0, 0, 0], [1, 1, 0], [0, 1, 1],
            [1, 0, 1], [0, 0, 1], [1, 1, 1], [0, 1, 0],
        ]
        if variant == "boundary":
            samples = [[0, 0, 0]]
        size = len(samples)
        dimensions = len(samples[0])
        nonzero = sum(value != 0 for row in samples for value in row)
        density = nonzero / (size * dimensions)
        expected_sparsity = min(1.0, density + 0.25) if variant == "negative" else 1.0 - density
        means = [sum(row[col] for row in samples) / size for col in range(dimensions)]
        variances = [
            sum((row[col] - means[col]) ** 2 for row in samples) / size
            for col in range(dimensions)
        ]
        valid = math.isclose(expected_sparsity, 1.0 - density, abs_tol=1e-12)
        ok = (
            artifact.get("sample_count") == size
            and artifact.get("dimensionality") == dimensions
            and artifact.get("nonzero_count") == nonzero
            and math.isclose(artifact.get("density", math.nan), density, abs_tol=1e-12)
            and math.isclose(artifact.get("sparsity", math.nan), expected_sparsity, abs_tol=1e-12)
            and artifact.get("feature_means") == means
            and artifact.get("feature_variances") == variances
            and artifact.get("distribution_profile") == ("CONSTANT" if all(value == 0 for value in variances) else "MIXED")
            and artifact.get("feature_calculation_valid") is valid
            and valid is (variant != "negative")
        )
    elif number == 663:
        tasks = (
            [{"difficulty": "EASY", "score": 0.99} for _ in range(20)] if variant == "negative"
            else [{"difficulty": "EASY", "score": 0.5}] if variant == "boundary"
            else (
                [{"difficulty": "EASY", "score": 0.99} for _ in range(8)]
                + [{"difficulty": "MEDIUM", "score": 0.85} for _ in range(6)]
                + [{"difficulty": "HARD", "score": 0.60} for _ in range(6)]
            )
        )
        coverage = sorted({row["difficulty"] for row in tasks})
        representative = coverage == ["EASY", "HARD", "MEDIUM"]
        ok = (
            artifact.get("task_count") == len(tasks)
            and artifact.get("difficulty_coverage") == coverage
            and artifact.get("task_scores") == [row["score"] for row in tasks]
            and artifact.get("representative_coverage") is representative
            and artifact.get("generalization_claim_allowed") is representative
            and artifact.get("coverage_gap_detected") is (not representative)
            and artifact.get("confidence_limit") == ("HIGH" if representative else "LOW")
        )
    elif number == 664:
        if variant == "negative":
            train_families, test_families = ["sorting", "graph", "sorting", "graph"], ["sorting", "graph"]
            train_scores, test_scores = [0.99, 0.98, 0.98, 0.99], [0.96, 0.95]
        elif variant == "boundary":
            train_families, test_families = ["sorting"], ["graph"]
            train_scores, test_scores = [0.90, 0.92], [0.90]
        else:
            train_families, test_families = ["sorting", "graph", "database", "network"], ["compiler", "security"]
            train_scores, test_scores = [0.95, 0.93, 0.94, 0.96], [0.72, 0.75]
        overlap = bool(set(train_families) & set(test_families))
        train_mean, test_mean = sum(train_scores) / len(train_scores), sum(test_scores) / len(test_scores)
        gap = train_mean - test_mean
        ok = (
            artifact.get("train_families") == train_families
            and artifact.get("test_families") == test_families
            and artifact.get("train_family_count") == len(set(train_families))
            and artifact.get("test_family_count") == len(set(test_families))
            and artifact.get("family_overlap") is overlap
            and math.isclose(artifact.get("train_score", math.nan), train_mean, abs_tol=1e-12)
            and math.isclose(artifact.get("test_score", math.nan), test_mean, abs_tol=1e-12)
            and math.isclose(artifact.get("generalization_gap", math.nan), gap, abs_tol=1e-12)
            and artifact.get("family_holdout_enforced") is (not overlap)
            and artifact.get("overfit_risk_detected") is (overlap or gap > 0.15)
        )
    elif number == 665:
        support_ids = [f"support-{index}" for index in range(5)]
        test_ids = support_ids[:4] if variant == "negative" else [f"test-{index}" for index in range(4)]
        support = [
            {"id": support_ids[index], "feature": index, "strategy": "LINEAR" if index < 2 else "BINARY"}
            for index in range(5)
        ]
        test = [
            {"id": test_ids[index], "feature": index + 1, "strategy": "LINEAR" if index == 3 else "BINARY"}
            for index in range(4)
        ]
        leakage = bool(set(support_ids) & set(test_ids))
        selected = "BINARY"
        predictions = [selected] * 4
        accuracy = sum(a == row["strategy"] for a, row in zip(predictions, test)) / 4
        baseline = sum("LINEAR" == row["strategy"] for row in test) / 4
        ok = (
            artifact.get("support_count") == 5
            and artifact.get("support_examples") == support
            and artifact.get("test_examples") == test
            and artifact.get("support_test_disjoint") is (not leakage)
            and artifact.get("leakage_detected") is leakage
            and artifact.get("selected_strategy") == selected
            and math.isclose(artifact.get("test_accuracy", math.nan), accuracy, abs_tol=1e-12)
            and math.isclose(artifact.get("baseline_accuracy", math.nan), baseline, abs_tol=1e-12)
            and artifact.get("beats_baseline") is (accuracy > baseline)
            and artifact.get("test_evaluation_eligible") is (not leakage)
        )
    elif number == 666:
        samples = [{"id": f"u-{index}", "features": [index % 4, index % 3]} for index in range(12)]
        reserved_present = variant == "negative"
        assumptions = ["feature_scale_is_stable", "unlabeled_sample_is_representative"]
        ok = (
            artifact.get("unlabeled_count") == len(samples)
            and artifact.get("unlabeled_samples") == samples
            and artifact.get("reserved_labels_present") is reserved_present
            and artifact.get("reserved_labels_accessed") is False
            and artifact.get("labels_used") is False
            and artifact.get("adaptation_assumptions") == assumptions
            and artifact.get("assumptions_recorded") is True
            and artifact.get("adaptation_status") == "UNSUPERVISED"
        )
    elif number == 667:
        train = [0.0, 0.1, -0.1, 0.2, -0.2]
        test = [1.0] if variant == "boundary" else [2.8, 3.1, 3.0]
        train_mean = sum(train) / len(train)
        test_mean = sum(test) / len(test)
        distance = abs(test_mean - train_mean)
        expected = distance > 1.0
        detected = expected and variant != "negative"
        ok = (
            math.isclose(artifact.get("train_feature_mean", math.nan), train_mean, abs_tol=1e-12)
            and math.isclose(artifact.get("test_feature_mean", math.nan), test_mean, abs_tol=1e-12)
            and math.isclose(artifact.get("shift_distance", math.nan), distance, abs_tol=1e-12)
            and artifact.get("ood_threshold") == 1.0
            and artifact.get("expected_ood") is expected
            and artifact.get("ood_detected") is detected
            and artifact.get("detection_miss_detected") is (expected and not detected)
            and artifact.get("confidence") == ("LOW" if detected else "CALIBRATED")
            and artifact.get("confidence_reduced") is detected
            and artifact.get("test_sample_count") == len(test)
        )
    elif number == 668:
        speed_scores = {"A": 0.99, "B": 0.80, "C": 0.60}
        memory_scores = {"A": 220.0, "B": 80.0, "C": 40.0}
        previous_rank = sorted(speed_scores, key=speed_scores.get, reverse=True)
        memory_rank = sorted(memory_scores, key=memory_scores.get)
        selected = "A" if variant == "negative" else "C"
        ok = (
            artifact.get("previous_objective") == "SPEED"
            and artifact.get("new_objective") == "MEMORY"
            and artifact.get("previous_ranking") == previous_rank
            and artifact.get("new_ranking") == memory_rank
            and artifact.get("selected_candidate") == selected
            and artifact.get("objective_updated") is (variant != "negative")
            and artifact.get("stale_ranking_reused") is (variant == "negative")
            and artifact.get("selected_memory_score") == memory_scores[selected]
            and artifact.get("selection_reason") == ("STALE_SPEED_RANKING" if variant == "negative" else "NEW_MEMORY_OBJECTIVE")
        )
    elif number == 669:
        candidates = {
            "A": {"latency_ms": 10, "memory_mb": 200, "accuracy": 0.95},
            "B": {"latency_ms": 15, "memory_mb": 100, "accuracy": 0.93},
            "C": {"latency_ms": 20, "memory_mb": 150, "accuracy": 0.97},
            "D": {"latency_ms": 12, "memory_mb": 90, "accuracy": 0.91},
            "E": {"latency_ms": 14, "memory_mb": 110, "accuracy": 0.90},
        }
        limits = {"latency_ms": 20, "memory_mb": 100 if variant == "boundary" else 128, "accuracy_min": 0.90}
        feasible = sorted(
            name for name, row in candidates.items()
            if row["latency_ms"] <= limits["latency_ms"] and row["memory_mb"] <= limits["memory_mb"]
            and row["accuracy"] >= limits["accuracy_min"]
        )
        dominated = set()
        for name, row in candidates.items():
            for other_name, other in candidates.items():
                if name != other_name and (
                    other["latency_ms"] <= row["latency_ms"]
                    and other["memory_mb"] <= row["memory_mb"]
                    and other["accuracy"] >= row["accuracy"]
                    and (other["latency_ms"] < row["latency_ms"] or other["memory_mb"] < row["memory_mb"] or other["accuracy"] > row["accuracy"])
                ):
                    dominated.add(name)
                    break
        frontier = sorted(set(candidates) - dominated)
        selected = "A" if variant == "negative" else "B"
        ok = (
            artifact.get("candidate_metrics") == candidates
            and artifact.get("constraints") == limits
            and artifact.get("feasible_candidates") == feasible
            and artifact.get("pareto_frontier") == frontier
            and artifact.get("selected_candidate") == selected
            and artifact.get("selected_is_feasible") is (selected in feasible)
            and artifact.get("constraint_violation_detected") is (selected not in feasible)
            and artifact.get("selection_explanation") == ("SCALAR_SCORE_IGNORED_CONSTRAINTS" if variant == "negative" else "FEASIBLE_PARETO_CHOICE")
            and artifact.get("objectives") == ["latency_ms", "memory_mb", "accuracy"]
        )
    else:
        candidates = {
            "A": {"memory_mb": 256, "score": 0.99},
            "B": {"memory_mb": 128, "score": 0.95},
            "C": {"memory_mb": 96, "score": 0.91},
        }
        feasible = ["B", "C"]
        selected = "A" if variant == "negative" else "B"
        ok = (
            artifact.get("memory_budget_mb") == 128
            and artifact.get("candidates") == candidates
            and artifact.get("feasible_candidates") == feasible
            and artifact.get("selected_candidate") == selected
            and artifact.get("selected_memory_mb") == candidates[selected]["memory_mb"]
            and artifact.get("selected_score") == candidates[selected]["score"]
            and artifact.get("hard_constraint_enforced") is (variant != "negative")
            and artifact.get("over_budget_candidate_rejected") is True
            and artifact.get("selected_is_feasible") is (variant != "negative")
            and artifact.get("hard_constraint_violation_detected") is (variant == "negative")
            and artifact.get("decision_reason") == ("MEAN_SCORE_OVERRIDES_LIMIT" if variant == "negative" else "FEASIBILITY_BEFORE_SCORE")
        )
    elif number == 671:
        rates = [0.001, 0.01, 0.1] if variant != "boundary" else [0.01]
        train = {0.001: 0.42, 0.01: 0.31, 0.1: 0.38}
        validation = {0.001: 0.40, 0.01: 0.20, 0.1: 0.27}
        test = {0.001: 0.35, 0.01: 0.24, 0.1: 0.10}
        if variant == "boundary":
            train, validation, test = {0.01: 0.3}, {0.01: 0.2}, {0.01: 0.2}
        split = "TEST" if variant == "negative" else "VALIDATION"
        scores = test if split == "TEST" else validation
        selected = min(rates, key=lambda rate: (scores[rate], rate))
        ok = (
            artifact.get("candidate_rates") == rates
            and artifact.get("train_losses") == {str(k): train[k] for k in rates}
            and artifact.get("validation_losses") == {str(k): validation[k] for k in rates}
            and artifact.get("test_losses") == {str(k): test[k] for k in rates}
            and artifact.get("selection_split") == split
            and artifact.get("selected_rate") == selected
            and artifact.get("test_used_for_selection") is (variant == "negative")
            and artifact.get("validation_based_decision") is (variant != "negative")
        )
    elif number == 672:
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
        ok = (
            artifact.get("seed") == number
            and artifact.get("budget") == budget
            and artifact.get("random_order") == random_order[:budget]
            and artifact.get("repeated_random_order") == repeated_order[:budget]
            and artifact.get("directed_order") == directed_order[:budget]
            and artifact.get("random_quality") == random_quality
            and artifact.get("directed_quality") == directed_quality
            and artifact.get("random_cost") == random_cost
            and artifact.get("directed_cost") == directed_cost
            and math.isclose(artifact.get("random_quality_per_evaluation", math.nan), sum(random_quality) / budget, abs_tol=1e-12)
            and math.isclose(artifact.get("directed_quality_per_evaluation", math.nan), sum(directed_quality) / budget, abs_tol=1e-12)
            and artifact.get("random_cost_per_evaluation") == 1.0
            and artifact.get("directed_cost_per_evaluation") == 1.0
            and artifact.get("seed_reproduced") is (variant != "negative")
            and artifact.get("quality_reported_per_evaluation") is (variant != "negative")
        )
    elif number == 673:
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
        risk = {name: row["estimated_mean"] - row["uncertainty"] for name, row in candidates.items()}
        selected = max(candidates, key=lambda name: candidates[name]["estimated_mean"]) if variant == "negative" else max(risk, key=risk.get)
        best = max(row["true_quality"] for row in candidates.values())
        regret = best - candidates[selected]["true_quality"]
        ok = (
            artifact.get("candidate_estimates") == candidates
            and artifact.get("risk_adjusted_scores") == risk
            and artifact.get("uncertainty_used") is (variant != "negative")
            and artifact.get("selection_basis") == ("MEAN_ONLY" if variant == "negative" else "LOWER_CONFIDENCE_BOUND")
            and artifact.get("selected_candidate") == selected
            and artifact.get("true_best_quality") == best
            and artifact.get("selected_true_quality") == candidates[selected]["true_quality"]
            and math.isclose(artifact.get("regret", math.nan), regret, abs_tol=1e-12)
            and artifact.get("uncertainty_reported") is True
        )
    elif number == 674:
        rewards = {"A": [0.8] * 10 + [0.2] * 10, "B": [0.4] * 10 + [0.9] * 10, "C": [0.6] * 20}
        budget = 3 if variant == "boundary" else 20
        selected_arms = ["A", "B", "C"][:budget]
        switch_at = None
        if budget > 3:
            current, low_streak = "A", 0
            for index in range(3, budget):
                if variant == "negative":
                    current = "A"
                if current == "A" and rewards["A"][index] < 0.5:
                    low_streak += 1
                else:
                    low_streak = 0
                if current == "A" and low_streak >= 2 and variant != "negative":
                    current, switch_at = "B", index + 1
                selected_arms.append(current)
        observed = [rewards[arm][index] for index, arm in enumerate(selected_arms)]
        totals = {arm: sum(values[:budget]) for arm, values in rewards.items()}
        rng = random.Random(number)
        random_arms = [rng.choice(["A", "B", "C"]) for _ in range(budget)]
        random_total = sum(rewards[arm][index] for index, arm in enumerate(random_arms))
        total, best_fixed = sum(observed), max(totals.values())
        ok = (
            artifact.get("budget") == budget
            and artifact.get("reward_table") == rewards
            and artifact.get("selected_arms") == selected_arms
            and artifact.get("observed_rewards") == observed
            and artifact.get("selected_total_reward") == total
            and artifact.get("fixed_baseline_rewards") == totals
            and artifact.get("best_fixed_total") == best_fixed
            and artifact.get("random_arms") == random_arms
            and math.isclose(artifact.get("random_total_reward", math.nan), random_total, abs_tol=1e-12)
            and artifact.get("adaptive_switch_at") == switch_at
            and artifact.get("allocation_adapted") is (switch_at is not None)
            and artifact.get("compared_with_baselines") is True
            and artifact.get("beats_best_fixed") is (total > best_fixed)
            and artifact.get("beats_random") is (total > random_total)
        )
    elif number == 675:
        rewards = [0.8] * 10 + ([0.8] * 5 if variant == "boundary" else [0.2] * 5)
        maximum_delay = 2
        required = 4 if variant == "negative" else 2
        streak, detection = 0, None
        for index, reward in enumerate(rewards):
            streak = streak + 1 if reward < 0.5 else 0
            if streak >= required:
                detection = index
                break
        change_index = 10 if variant != "boundary" else None
        delay = detection - change_index if detection is not None and change_index is not None else None
        false_alarm = detection is not None and change_index is None
        ok = (
            artifact.get("rewards") == rewards
            and artifact.get("threshold") == 0.5
            and artifact.get("pre_registered_max_delay") == maximum_delay
            and artifact.get("required_consecutive_below_threshold") == required
            and artifact.get("change_index") == change_index
            and artifact.get("detection_index") == detection
            and artifact.get("detection_delay") == delay
            and artifact.get("false_alarm") is false_alarm
            and artifact.get("change_detected_in_budget") is (detection is not None and (delay is None or delay <= maximum_delay))
        )
    elif number == 676:
        train = {"logic": {"A": 0.95, "B": 0.7, "C": 0.6}, "graph": {"A": 0.6, "B": 0.7, "C": 0.95}}
        test = {
            "compiler": {"family": "logic", "rewards": {"A": 0.96, "B": 0.75, "C": 0.65}},
            "security": {"family": "graph", "rewards": {"A": 0.65, "B": 0.75, "C": 0.96}},
        }
        policy = {family: max(scores, key=scores.get) for family, scores in train.items()}
        leaked = variant == "negative"
        if leaked:
            policy.update({"logic": "B", "graph": "B"})
        selected = {task: policy[row["family"]] for task, row in test.items()}
        returns = {task: row["rewards"][selected[task]] for task, row in test.items()}
        fixed = {learner: sum(row["rewards"][learner] for row in test.values()) / len(test) for learner in ("A", "B", "C")}
        meta_mean = sum(returns.values()) / len(returns)
        best_fixed = max(fixed.values())
        ok = (
            artifact.get("training_policy") == policy
            and artifact.get("training_families") == ["graph", "logic"]
            and artifact.get("test_tasks") == test
            and artifact.get("selected_learners") == selected
            and artifact.get("test_returns") == returns
            and math.isclose(artifact.get("meta_policy_mean_return", math.nan), meta_mean, abs_tol=1e-12)
            and artifact.get("fixed_learner_mean_returns") == fixed
            and artifact.get("best_fixed_return") == best_fixed
            and artifact.get("test_used_to_train") is leaked
            and artifact.get("test_evaluation_eligible") is (not leaked)
            and artifact.get("beats_best_fixed") is (meta_mean > best_fixed)
        )
    elif number == 677:
        learned = [0.9, 0.92, 0.91, 0.9, 0.93, 0.91, 0.92, 0.9, 0.91, 0.92]
        random_scores = [0.7, 0.72, 0.68, 0.71, 0.69, 0.73, 0.7, 0.71, 0.69, 0.72]
        fixed_scores = [0.82, 0.81, 0.83, 0.8, 0.82, 0.81, 0.82, 0.83, 0.8, 0.82]
        if variant == "negative":
            learned = [0.65, 0.66, 0.64, 0.67, 0.65, 0.66, 0.64, 0.65, 0.67, 0.66]
        if variant == "boundary":
            learned = fixed_scores[:]
        def interval(left: list[float], right: list[float]) -> dict:
            differences = [a - b for a, b in zip(left, right)]
            mean = sum(differences) / len(differences)
            variance = sum((value - mean) ** 2 for value in differences) / (len(differences) - 1)
            margin = 1.96 * math.sqrt(variance / len(differences))
            return {"mean_difference": mean, "lower_95": mean - margin, "upper_95": mean + margin, "n": len(differences)}
        against_random = interval(learned, random_scores)
        against_fixed = interval(learned, fixed_scores)
        ok = (
            artifact.get("learned_scores") == learned
            and artifact.get("random_selector_scores") == random_scores
            and artifact.get("best_fixed_scores") == fixed_scores
            and math.isclose(artifact.get("learned_mean", math.nan), sum(learned) / 10, abs_tol=1e-12)
            and math.isclose(artifact.get("random_mean", math.nan), sum(random_scores) / 10, abs_tol=1e-12)
            and math.isclose(artifact.get("best_fixed_mean", math.nan), sum(fixed_scores) / 10, abs_tol=1e-12)
            and artifact.get("learned_vs_random") == against_random
            and artifact.get("learned_vs_best_fixed") == against_fixed
            and artifact.get("improves_both") is (against_random["mean_difference"] > 0 and against_fixed["mean_difference"] > 0)
            and artifact.get("uncertainty_intervals_reported") is True
        )
    elif number == 678:
        full = [0.80, 0.83, 0.81, 0.84, 0.82, 0.85, 0.83, 0.82]
        ablated = [0.74, 0.75, 0.73, 0.76, 0.74, 0.77, 0.75, 0.74]
        if variant == "boundary":
            ablated = full[:]
        differences = [left - right for left, right in zip(full, ablated)]
        effect = sum(differences) / len(differences)
        randomized = variant != "negative"
        ok = (
            artifact.get("full_feature_scores") == full
            and artifact.get("ablated_scores") == ablated
            and artifact.get("paired_differences") == differences
            and math.isclose(artifact.get("mean_effect", math.nan), effect, abs_tol=1e-12)
            and artifact.get("randomized_intervention") is randomized
            and artifact.get("correlational_only") is (not randomized)
            and artifact.get("causal_claimed") is (not randomized)
            and artifact.get("impact_quantified") is True
        )
    elif number == 679:
        enabled = [0.90, 0.91, 0.89, 0.92, 0.90, 0.91, 0.92, 0.90]
        disabled = [0.75, 0.76, 0.74, 0.78, 0.75, 0.77, 0.76, 0.75]
        if variant == "negative":
            enabled = disabled[:]
        differences = [left - right for left, right in zip(enabled, disabled)]
        contribution = sum(differences) / len(differences)
        ok = (
            artifact.get("selector_enabled_scores") == enabled
            and artifact.get("selector_disabled_scores") == disabled
            and artifact.get("paired_differences") == differences
            and math.isclose(artifact.get("estimated_contribution", math.nan), contribution, abs_tol=1e-12)
            and artifact.get("contribution_measured") is True
            and artifact.get("ablation_effect_detected") is (contribution > 0.05)
        )
    else:
        cases = [
            {"n": 10, "sorted": True, "expected": "LINEAR"},
            {"n": 10000, "sorted": True, "expected": "BINARY"},
            {"n": 100000, "sorted": True, "expected": "BINARY"},
            {"n": 100, "sorted": False, "expected": "LINEAR"},
        ]
        corrupted = variant != "boundary"
        predictions = []
        for case in cases:
            if corrupted and case["sorted"]:
                predictions.append("LINEAR" if case["n"] > 1000 else "BINARY")
            else:
                predictions.append("BINARY" if case["sorted"] and case["n"] > 10 else "LINEAR")
        mismatches = [i for i, (prediction, case) in enumerate(zip(predictions, cases)) if prediction != case["expected"]]
        detected = bool(mismatches)
        enabled = corrupted and variant == "negative"
        ok = (
            artifact.get("corrupted_rule_present") is corrupted
            and artifact.get("test_cases") == cases
            and artifact.get("predictions") == predictions
            and artifact.get("mismatch_indices") == mismatches
            and artifact.get("degradation_detected") is (detected and not enabled)
            and artifact.get("selector_enabled") is enabled
            and artifact.get("deployment_blocked") is (detected and not enabled)
            and artifact.get("adversarial_suite_ran") is True
        )
    return {"ok": bool(ok), "method": "independent recomputation of meta-data splits, feature statistics, family holdout, adaptation leakage, OOD, objective and resource constraints"}


def _bound(case_id: str, arguments: dict, observed: dict) -> dict:
    if arguments.get("case_id") != case_id:
        return {"ok": False, "method": "capability identifier binding"}
    return d14_meta_oracle(arguments, observed)


def meta_dataset_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0661", arguments, observed)


def meta_feature_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0662", arguments, observed)


def bias_coverage_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0663", arguments, observed)


def family_holdout_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0664", arguments, observed)


def few_shot_holdout_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0665", arguments, observed)


def unlabeled_adaptation_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0666", arguments, observed)


def ood_shift_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0667", arguments, observed)


def objective_change_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0668", arguments, observed)


def pareto_selector_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0669", arguments, observed)


def hard_memory_limit_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0670", arguments, observed)



def learning_rate_validation_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0671", arguments, observed)


def exploration_budget_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0672", arguments, observed)


def uncertainty_exploitation_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0673", arguments, observed)


def adaptive_bandit_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0674", arguments, observed)


def regime_change_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0675", arguments, observed)


def meta_policy_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0676", arguments, observed)


def improvement_attribution_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0677", arguments, observed)


def meta_feature_ablation_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0678", arguments, observed)


def selector_ablation_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0679", arguments, observed)


def corrupted_selector_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0680", arguments, observed)
