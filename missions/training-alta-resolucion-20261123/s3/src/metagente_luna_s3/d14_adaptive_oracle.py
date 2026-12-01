"""Independent second-path oracle for D14 adaptive cases INF-0671..0680."""
from __future__ import annotations

import hashlib
import json
import math
import random
import statistics


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _interval(values: list[float]) -> tuple[float, float]:
    mean = _mean(values)
    margin = 1.96 * statistics.pstdev(values) / math.sqrt(len(values))
    return (round(mean - margin, 6), round(mean + margin, 6))


def d14_adaptive_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not case_id.startswith("MGL5-INF-"):
        return {"ok": False, "method": "source case binding"}
    try:
        number = int(case_id[-4:])
    except ValueError:
        return {"ok": False, "method": "source case parsing"}
    if (not 671 <= number <= 680 or variant not in {"normal", "negative", "boundary"}
            or not isinstance(fixture, dict) or fixture.get("seed") != number
            or observed.get("case_id") != case_id or observed.get("variant") != variant
            or observed.get("seed") != number):
        return {"ok": False, "method": "case, variant and seed binding"}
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
        return {"ok": False, "method": "artifact shape"}
    encoded = _canonical(artifact)
    if (observed.get("artifact_bytes") != len(encoded)
            or observed.get("artifact_sha256") != hashlib.sha256(encoded).hexdigest()):
        return {"ok": False, "method": "artifact digest"}

    ok = False
    if number == 671:
        validation = artifact.get("validation_scores", {})
        rates = artifact.get("learning_rates", [])
        if len(rates) == 3 and set(validation) == set(rates):
            chosen = min(validation, key=lambda rate: (-validation[rate], float(rate)))
            ok = (
                artifact.get("selected_rate") == chosen
                and artifact.get("selected_validation_score") == validation[chosen]
                and artifact.get("selection_source") == "VALIDATION"
                and artifact.get("test_used_for_selection") is False
                and artifact.get("test_leakage_rejected") is (variant == "negative")
                and artifact.get("tie_break") == ("SMALLEST_RATE" if variant == "boundary" else "NOT_NEEDED")
                and (variant != "negative" or artifact.get("test_scores_reported_after_selection", {}).get("0.1") > validation["0.1"])
            )
    elif number == 672:
        budget = 2 if variant == "boundary" else 10
        requested = 14 if variant == "negative" else budget
        accepted = min(requested, budget)
        random_count = accepted // 2
        directed_count = accepted - random_count
        rng = random.Random(672)
        random_rewards = [round(rng.uniform(0.55, 0.85), 6) for _ in range(random_count)]
        directed_rewards = [round(0.72 + 0.015 * index, 6) for index in range(directed_count)]
        ok = (
            artifact.get("seed") == 672
            and artifact.get("requested_budget") == requested
            and artifact.get("enforced_budget") == budget
            and artifact.get("accepted_evaluations") == accepted
            and artifact.get("evaluation_counts") == {"random": random_count, "directed": directed_count}
            and artifact.get("random_rewards") == random_rewards
            and artifact.get("directed_rewards") == directed_rewards
            and artifact.get("budget_enforced") is True
            and artifact.get("overrun_rejected") is (variant == "negative")
            and artifact.get("seed_reproducible") is True
            and set(artifact.get("quality_per_evaluation", {})) == {"random", "directed"}
            and set(artifact.get("total_cost", {})) == {"random", "directed"}
        )
    elif number == 673:
        means = artifact.get("candidate_means", {})
        deviations = artifact.get("candidate_standard_deviations", {})
        weight = artifact.get("uncertainty_weight")
        scores = {key: round(means[key] - weight * deviations[key], 6) for key in means}
        selected = min(scores, key=lambda key: (-scores[key], key))
        ok = (
            set(means) == {"A", "B", "C"}
            and set(deviations) == {"A", "B", "C"}
            and isinstance(weight, (int, float)) and weight > 0
            and artifact.get("risk_adjusted_scores") == scores
            and artifact.get("selected_candidate") == selected
            and artifact.get("regret") == round(max(means.values()) - means[selected], 6)
            and artifact.get("regret_measured") is True
            and artifact.get("uncertainty_penalty_applied") is True
            and artifact.get("zero_uncertainty_rejected") is (variant == "negative")
        )
    elif number == 674:
        rewards = artifact.get("reward_streams", {})
        selected = artifact.get("selected_arms", [])
        if set(rewards) == {"A", "B", "C"} and len(selected) == 16:
            reference = []
            if variant == "negative":
                reference = ["A"] * 16
            else:
                for index in range(16):
                    if index < 3:
                        reference.append(("A", "B", "C")[index])
                    else:
                        start = max(0, index - 3)
                        scores = {arm: _mean(values[start:index]) for arm, values in rewards.items()}
                        reference.append(min(scores, key=lambda arm: (-scores[arm], arm)))
            realized = [rewards[arm][index] for index, arm in enumerate(reference)]
            fixed = {arm: _mean(values) for arm, values in rewards.items()}
            shift = artifact.get("regime_change_index")
            first_new = next((i for i, arm in enumerate(reference) if i >= 8 and arm == "C"), None)
            delay = None if shift is None else first_new - shift
            ok = (
                selected == reference
                and artifact.get("policy_reward") == round(_mean(realized), 6)
                and artifact.get("best_fixed_reward") == round(max(fixed.values()), 6)
                and artifact.get("adaptive_gain_over_best_fixed") == round(_mean(realized) - max(fixed.values()), 6)
                and artifact.get("regime_change_detected") is (variant != "boundary")
                and artifact.get("adaptation_delay") == delay
                and artifact.get("reward_feedback") == ("IGNORED" if variant == "negative" else "FULL_INFORMATION_SYNTHETIC")
                and artifact.get("adaptation_failure_detected") is (variant == "negative")
                and artifact.get("baseline_comparison_complete") is True
            )
    elif number == 675:
        values = artifact.get("measurements", [])
        if len(values) == 12:
            baseline = _mean(values[:6])
            detected = next(
                (index for index in range(8, len(values))
                 if abs(_mean(values[index - 2:index + 1]) - baseline) >= artifact.get("threshold", math.inf)),
                None,
            )
            delay = None if detected is None else detected - 6
            ok = (
                artifact.get("baseline_mean") == baseline
                and artifact.get("window") == 3
                and artifact.get("max_detection_delay") == (1 if variant == "negative" else 2)
                and artifact.get("detected") is (detected is not None)
                and artifact.get("detection_index") == detected
                and artifact.get("detection_delay") == delay
                and artifact.get("within_preregistered_delay") is (delay is None if variant == "boundary" else delay <= (1 if variant == "negative" else 2))
                and artifact.get("false_alarm") is (detected is not None if variant == "boundary" else False)
            )
    elif number == 676:
        train = artifact.get("train_tasks", [])
        test = artifact.get("test_tasks", [])
        policy = artifact.get("policy", {})
        if train and test and set(policy) == {"SMALL", "MEDIUM", "LARGE"}:
            expected_policy = {
                family: min(
                    {row["best_learner"] for row in train if row["family"] == family},
                    key=lambda learner: (
                        -sum(row["best_learner"] == learner for row in train if row["family"] == family),
                        learner,
                    ),
                )
                for family in ("SMALL", "MEDIUM", "LARGE")
            }
            returns = [row["rewards"][policy[row["family"]]] for row in test]
            fixed = {learner: _mean([row["rewards"][learner] for row in test]) for learner in ("A", "B", "C")}
            ok = (
                policy == expected_policy
                and artifact.get("selected_learners") == [policy[row["family"]] for row in test]
                and artifact.get("test_returns") == returns
                and artifact.get("policy_mean_return") == round(_mean(returns), 6)
                and artifact.get("best_fixed_mean_return") == round(max(fixed.values()), 6)
                and artifact.get("test_tasks_used_in_policy_fit") is False
                and artifact.get("test_leakage_rejected") is (variant == "negative")
                and artifact.get("generalization_measured") is True
            )
    elif number == 677:
        learned = artifact.get("learned_selector", [])
        random_values = artifact.get("random_selector", [])
        fixed = artifact.get("best_fixed_selector", [])
        if len(learned) == len(random_values) == len(fixed) == 5:
            imp_random = [a - b for a, b in zip(learned, random_values, strict=True)]
            imp_fixed = [a - b for a, b in zip(learned, fixed, strict=True)]
            ci_random, ci_fixed = _interval(imp_random), _interval(imp_fixed)
            ok = (
                artifact.get("mean_learned") == round(_mean(learned), 6)
                and artifact.get("mean_random") == round(_mean(random_values), 6)
                and artifact.get("mean_best_fixed") == round(_mean(fixed), 6)
                and artifact.get("improvement_over_random") == round(_mean(imp_random), 6)
                and artifact.get("improvement_over_best_fixed") == round(_mean(imp_fixed), 6)
                and artifact.get("ci_improvement_random") == list(ci_random)
                and artifact.get("ci_improvement_best_fixed") == list(ci_fixed)
                and artifact.get("uncertainty_reported") is True
                and artifact.get("superiority_claimed") is (ci_random[0] > 0 and ci_fixed[0] > 0)
                and artifact.get("no_overclaim") is (variant != "negative" or ci_fixed[0] <= 0)
            )
    elif number == 678:
        full, ablated = artifact.get("full_scores", []), artifact.get("ablated_scores", [])
        if len(full) == len(ablated) == 5:
            differences = [a - b for a, b in zip(full, ablated, strict=True)]
            ci = _interval(differences)
            ok = (
                artifact.get("paired_differences") == differences
                and artifact.get("mean_impact") == round(_mean(differences), 6)
                and artifact.get("confidence_interval") == list(ci)
                and artifact.get("impact_quantified") is True
                and artifact.get("causal_attribution_valid") is (variant != "negative")
                and artifact.get("correlation_only_claim") is (variant == "negative")
                and artifact.get("confounder_detected") is (variant == "negative")
            )
    elif number == 679:
        enabled = artifact.get("selector_enabled_scores", [])
        disabled = artifact.get("selector_disabled_scores", [])
        if len(enabled) == len(disabled) == 4:
            differences = [a - b for a, b in zip(enabled, disabled, strict=True)]
            verified = artifact.get("selector_disabled_verified") is (variant != "negative")
            ok = (
                artifact.get("paired_differences") == differences
                and artifact.get("mean_selector_contribution") == round(_mean(differences), 6)
                and verified
                and artifact.get("contribution_measured") is verified
                and artifact.get("false_attribution_blocked") is (variant == "negative")
            )
    elif number == 680:
        suite = artifact.get("suite", [])
        count = 1 if variant == "boundary" else 5
        ok = (
            len(suite) == count
            and artifact.get("suite_size") == count
            and artifact.get("corrupt_rules_injected") == count
            and artifact.get("corrupt_rules_detected") == count
            and all(row.get("detected") is True and row.get("reference") != row.get("corrupted") for row in suite)
            and artifact.get("detection_rate") == 1.0
            and artifact.get("bypass_rejected") is (variant == "negative")
            and artifact.get("deployment_gate_closed") is True
            and artifact.get("candidate_enabled") is False
            and artifact.get("activation_before_adversarial_pass") is False
        )
    return {"ok": bool(ok), "method": "Independent D14 adaptive-selection, validation, exploration, exploitation, bandit, attribution and adversarial recomputation"}


def _bound(case_id: str, arguments: dict, observed: dict) -> dict:
    if arguments.get("case_id") != case_id:
        return {"ok": False, "method": "capability identifier binding"}
    return d14_adaptive_oracle(arguments, observed)


def learning_rate_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0671", arguments, observed)


def exploration_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0672", arguments, observed)


def exploitation_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0673", arguments, observed)


def bandit_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0674", arguments, observed)


def regime_shift_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0675", arguments, observed)


def meta_policy_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0676", arguments, observed)


def improvement_attribution_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0677", arguments, observed)


def feature_ablation_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0678", arguments, observed)


def selector_ablation_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0679", arguments, observed)


def corrupt_selector_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0680", arguments, observed)
