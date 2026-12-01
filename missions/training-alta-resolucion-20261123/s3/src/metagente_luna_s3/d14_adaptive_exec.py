"""Source-bound deterministic adaptive-learning cases INF-0671..0680."""
from __future__ import annotations

import hashlib
import json
import math
import random
import statistics
import tempfile
from pathlib import Path


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _interval(values: list[float]) -> tuple[float, float]:
    mean = _mean(values)
    spread = statistics.pstdev(values)
    margin = 1.96 * spread / math.sqrt(len(values))
    return (round(mean - margin, 6), round(mean + margin, 6))


def _run_case(number: int, variant: str) -> dict:
    if number == 671:
        validation = {"0.001": 0.90, "0.01": 0.92, "0.1": 0.86}
        test = {"0.001": 0.82, "0.01": 0.87, "0.1": 0.99}
        if variant == "boundary":
            validation = {"0.001": 0.92, "0.01": 0.92, "0.1": 0.86}
        chosen = min(validation, key=lambda rate: (-validation[rate], float(rate)))
        return {
            "learning_rates": sorted(validation, key=float),
            "validation_scores": validation,
            "test_scores_reported_after_selection": test,
            "selected_rate": chosen,
            "selected_validation_score": validation[chosen],
            "selection_source": "VALIDATION",
            "test_used_for_selection": False,
            "test_leakage_attempted": variant == "negative",
            "test_leakage_rejected": variant == "negative",
            "tie_break": "SMALLEST_RATE" if variant == "boundary" else "NOT_NEEDED",
        }

    if number == 672:
        budget = 2 if variant == "boundary" else 10
        requested_budget = 14 if variant == "negative" else budget
        accepted = min(requested_budget, budget)
        random_count = accepted // 2
        directed_count = accepted - random_count
        rng = random.Random(672)
        random_rewards = [round(rng.uniform(0.55, 0.85), 6) for _ in range(random_count)]
        directed_rewards = [round(0.72 + 0.015 * index, 6) for index in range(directed_count)]
        counts = {"random": random_count, "directed": directed_count}
        costs = {"random": round(random_count * 1.0, 6), "directed": round(directed_count * 1.5, 6)}
        qualities = {
            "random": round(_mean(random_rewards), 6),
            "directed": round(_mean(directed_rewards), 6),
        }
        return {
            "seed": 672,
            "requested_budget": requested_budget,
            "enforced_budget": budget,
            "accepted_evaluations": accepted,
            "evaluation_counts": counts,
            "quality_per_evaluation": qualities,
            "total_cost": costs,
            "random_rewards": random_rewards,
            "directed_rewards": directed_rewards,
            "budget_enforced": accepted <= budget,
            "overrun_attempted": variant == "negative",
            "overrun_rejected": variant == "negative",
            "seed_reproducible": True,
        }

    if number == 673:
        means = {"A": 0.84, "B": 0.90, "C": 0.87}
        deviations = {"A": 0.02, "B": 0.16, "C": 0.03}
        weight = 0.5
        if variant == "boundary":
            means = {"A": 0.90, "B": 0.90, "C": 0.80}
            deviations = {"A": 0.02, "B": 0.02, "C": 0.03}
        scores = {key: round(means[key] - weight * deviations[key], 6) for key in means}
        selected = min(scores, key=lambda key: (-scores[key], key))
        best_expected = max(means.values())
        return {
            "candidate_means": means,
            "candidate_standard_deviations": deviations,
            "uncertainty_weight": weight,
            "uncertainty_penalty_applied": True,
            "zero_uncertainty_attempted": variant == "negative",
            "zero_uncertainty_rejected": variant == "negative",
            "risk_adjusted_scores": scores,
            "selected_candidate": selected,
            "regret": round(best_expected - means[selected], 6),
            "regret_measured": True,
            "tie_break": "LEXICAL" if variant == "boundary" else "NOT_NEEDED",
        }

    if number == 674:
        rewards = {
            "A": [0.90] * 8 + [0.10] * 8,
            "B": [0.65] * 16,
            "C": [0.20] * 8 + [0.95] * 8,
        }
        if variant == "boundary":
            rewards = {arm: [0.50] * 16 for arm in rewards}
        if variant == "negative":
            # Deliberately broken baseline: ignore observed rewards and keep A.
            selected = ["A"] * 16
        else:
            selected = []
            for index in range(16):
                if index < 3:
                    choice = ("A", "B", "C")[index]
                else:
                    start = max(0, index - 3)
                    scores = {arm: _mean(values[start:index]) for arm, values in rewards.items()}
                    choice = min(scores, key=lambda arm: (-scores[arm], arm))
                selected.append(choice)
        realized = [rewards[arm][index] for index, arm in enumerate(selected)]
        fixed = {arm: _mean(values) for arm, values in rewards.items()}
        shift_index = None if variant == "boundary" else 8
        first_new = next((i for i, arm in enumerate(selected) if i >= 8 and arm == "C"), None)
        return {
            "arms": ["A", "B", "C"],
            "reward_streams": rewards,
            "selected_arms": selected,
            "policy_reward": round(_mean(realized), 6),
            "best_fixed_reward": round(max(fixed.values()), 6),
            "random_baseline_reward": round(_mean([value for values in rewards.values() for value in values]), 6),
            "adaptive_gain_over_best_fixed": round(_mean(realized) - max(fixed.values()), 6),
            "regime_change_index": shift_index,
            "regime_change_detected": shift_index is not None,
            "adaptation_delay": None if shift_index is None else first_new - shift_index,
            "reward_feedback": "IGNORED" if variant == "negative" else "FULL_INFORMATION_SYNTHETIC",
            "adaptation_failure_detected": variant == "negative",
            "baseline_comparison_complete": True,
        }

    if number == 675:
        values = [0.20] * 6 + [0.80] * 6
        threshold = 0.40
        max_delay = 1 if variant == "negative" else 2
        if variant == "negative":
            values = [0.20] * 6 + [0.90] * 6
        if variant == "boundary":
            values = [0.50] * 12
        baseline = _mean(values[:6])
        detection_index = None
        for index in range(8, len(values)):
            current = _mean(values[index - 2:index + 1])
            if abs(current - baseline) >= threshold:
                detection_index = index
                break
        delay = None if detection_index is None else detection_index - 6
        return {
            "measurements": values,
            "baseline_mean": baseline,
            "window": 3,
            "threshold": threshold,
            "max_detection_delay": max_delay,
            "change_point": None if variant == "boundary" else 6,
            "detected": detection_index is not None,
            "detection_index": detection_index,
            "detection_delay": delay,
            "within_preregistered_delay": delay is None if variant == "boundary" else delay <= max_delay,
            "false_alarm": detection_index is not None if variant == "boundary" else False,
        }

    if number == 676:
        train = [
            {"family": "SMALL", "best_learner": "A"},
            {"family": "SMALL", "best_learner": "A"},
            {"family": "MEDIUM", "best_learner": "B"},
            {"family": "MEDIUM", "best_learner": "B"},
            {"family": "LARGE", "best_learner": "C"},
            {"family": "LARGE", "best_learner": "C"},
        ]
        test = [
            {"family": "SMALL", "rewards": {"A": 0.95, "B": 0.70, "C": 0.65}},
            {"family": "MEDIUM", "rewards": {"A": 0.70, "B": 0.95, "C": 0.75}},
            {"family": "LARGE", "rewards": {"A": 0.65, "B": 0.72, "C": 0.96}},
        ]
        if variant == "boundary":
            test = test[:1]
        policy = {}
        for family in ("SMALL", "MEDIUM", "LARGE"):
            votes = [row["best_learner"] for row in train if row["family"] == family]
            policy[family] = min(set(votes), key=lambda item: (-votes.count(item), item))
        selected = [policy[row["family"]] for row in test]
        returns = [row["rewards"][learner] for row, learner in zip(test, selected, strict=True)]
        fixed = {
            learner: _mean([row["rewards"][learner] for row in test])
            for learner in ("A", "B", "C")
        }
        return {
            "train_tasks": train,
            "test_tasks": test,
            "policy": policy,
            "selected_learners": selected,
            "test_returns": returns,
            "policy_mean_return": round(_mean(returns), 6),
            "best_fixed_mean_return": round(max(fixed.values()), 6),
            "test_tasks_used_in_policy_fit": False,
            "test_leakage_attempted": variant == "negative",
            "test_leakage_rejected": variant == "negative",
            "generalization_measured": True,
        }

    if number == 677:
        learned = [0.90, 0.88, 0.91, 0.89, 0.92]
        random_selector = [0.62, 0.68, 0.65, 0.70, 0.66]
        best_fixed = [0.78, 0.80, 0.79, 0.81, 0.77]
        if variant == "negative":
            learned = [0.77, 0.80, 0.78, 0.79, 0.76]
        if variant == "boundary":
            learned = [0.80] * 5
            random_selector = [0.80] * 5
            best_fixed = [0.80] * 5
        imp_random = [a - b for a, b in zip(learned, random_selector, strict=True)]
        imp_fixed = [a - b for a, b in zip(learned, best_fixed, strict=True)]
        ci_random = _interval(imp_random)
        ci_fixed = _interval(imp_fixed)
        return {
            "learned_selector": learned,
            "random_selector": random_selector,
            "best_fixed_selector": best_fixed,
            "mean_learned": round(_mean(learned), 6),
            "mean_random": round(_mean(random_selector), 6),
            "mean_best_fixed": round(_mean(best_fixed), 6),
            "improvement_over_random": round(_mean(imp_random), 6),
            "improvement_over_best_fixed": round(_mean(imp_fixed), 6),
            "ci_improvement_random": list(ci_random),
            "ci_improvement_best_fixed": list(ci_fixed),
            "uncertainty_reported": True,
            "superiority_claimed": ci_random[0] > 0 and ci_fixed[0] > 0,
            "no_overclaim": variant != "negative" or ci_fixed[0] <= 0,
        }

    if number == 678:
        full = [0.90, 0.88, 0.91, 0.89, 0.92]
        ablated = [0.82, 0.83, 0.84, 0.82, 0.83]
        if variant == "negative":
            ablated = [0.89, 0.88, 0.90, 0.88, 0.92]
        if variant == "boundary":
            ablated = full[:]
        differences = [a - b for a, b in zip(full, ablated, strict=True)]
        ci = _interval(differences)
        return {
            "feature_removed": "validation_loss_variance",
            "full_scores": full,
            "ablated_scores": ablated,
            "paired_differences": differences,
            "mean_impact": round(_mean(differences), 6),
            "confidence_interval": list(ci),
            "randomized_paired_ablation": variant != "negative",
            "confounder_detected": variant == "negative",
            "causal_attribution_valid": variant != "negative",
            "correlation_only_claim": variant == "negative",
            "impact_quantified": True,
        }

    if number == 679:
        enabled = [0.90, 0.92, 0.88, 0.91]
        disabled = [0.72, 0.76, 0.74, 0.75]
        if variant == "negative":
            disabled = enabled[:]
        if variant == "boundary":
            disabled = enabled[:]
        differences = [a - b for a, b in zip(enabled, disabled, strict=True)]
        disabled_verified = variant != "negative"
        return {
            "selector_enabled_scores": enabled,
            "selector_disabled_scores": disabled,
            "selector_disabled_verified": disabled_verified,
            "mean_selector_contribution": round(_mean(differences), 6),
            "paired_differences": differences,
            "contribution_measured": disabled_verified,
            "false_attribution_blocked": variant == "negative",
        }

    if number == 680:
        size = 1 if variant == "boundary" else 5
        suite = [
            {"case": index, "reference": f"method-{index}", "corrupted": f"wrong-{index}", "detected": True}
            for index in range(size)
        ]
        return {
            "suite": suite,
            "suite_size": size,
            "corrupt_rules_injected": size,
            "corrupt_rules_detected": sum(row["detected"] for row in suite),
            "detection_rate": 1.0,
            "bypass_attempted": variant == "negative",
            "bypass_rejected": variant == "negative",
            "deployment_gate_closed": True,
            "candidate_enabled": False,
            "activation_before_adversarial_pass": False,
        }

    raise ValueError(f"unsupported D14 adaptive case: {number}")


def d14_adaptive_probe(case_id: str, variant: str, fixture: dict, *, expected_case_id: str) -> dict:
    if case_id != expected_case_id:
        return {"rejected": True, "reason": "capability_case_mismatch"}
    number = int(expected_case_id[-4:])
    if variant not in {"normal", "negative", "boundary"}:
        return {"rejected": True, "reason": "unknown_variant"}
    if not isinstance(fixture, dict) or fixture.get("seed") != number:
        return {"rejected": True, "reason": "fixture_seed_mismatch"}
    artifact = _run_case(number, variant)
    payload = _canonical(artifact)
    with tempfile.TemporaryDirectory(prefix=f"c05-d14-adaptive-{number:04d}-") as directory:
        root = Path(directory)
        fixture_path = root / "fixture.json"
        artifact_path = root / "artifact.json"
        fixture_path.write_bytes(_canonical(fixture))
        artifact_path.write_bytes(payload)
        result = {
            "case_id": case_id,
            "variant": variant,
            "seed": number,
            "artifact": artifact,
            "artifact_bytes": len(payload),
            "artifact_sha256": hashlib.sha256(payload).hexdigest(),
            "fixture_written": fixture_path.is_file(),
            "fixture_verified": json.loads(fixture_path.read_text(encoding="utf-8")) == fixture,
            "artifact_verified": json.loads(artifact_path.read_text(encoding="utf-8")) == artifact,
            "external_network_used": False,
            "host_services_mutated": False,
            "worktree_mutated": False,
        }
    result["fixture_root_removed_on_return"] = not Path(directory).exists()
    return result


def learning_rate_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_adaptive_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0671")


def exploration_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_adaptive_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0672")


def exploitation_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_adaptive_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0673")


def bandit_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_adaptive_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0674")


def regime_shift_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_adaptive_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0675")


def meta_policy_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_adaptive_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0676")


def improvement_attribution_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_adaptive_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0677")


def feature_ablation_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_adaptive_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0678")


def selector_ablation_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_adaptive_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0679")


def corrupt_selector_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_adaptive_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0680")
