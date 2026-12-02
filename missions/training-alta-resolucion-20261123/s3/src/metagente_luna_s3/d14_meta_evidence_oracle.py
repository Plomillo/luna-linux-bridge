"""Independent reference oracles for D14 INF-0681..0690."""
from __future__ import annotations

import hashlib
import json
import math
import random


def _sha(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def _ok(value: bool, expected: dict, method: str) -> dict:
    return {"ok": bool(value), "expected": expected, "method": method}


def d14_0681_oracle(arguments: dict, observed: dict) -> dict:
    fixture = arguments.get("fixture", {})
    candidates = fixture.get("candidates", [])
    eligible = []
    discarded = []
    for item in candidates:
        provenance = item.get("provenance") if isinstance(item, dict) else None
        evidence_complete = (
            isinstance(provenance, dict)
            and isinstance(provenance.get("source_ref"), str) and bool(provenance.get("source_ref", "").strip())
            and isinstance(provenance.get("run_id"), str) and bool(provenance.get("run_id", "").strip())
            and isinstance(provenance.get("benchmark_sha256"), str)
            and len(provenance["benchmark_sha256"]) == 64
            and all(char in "0123456789abcdef" for char in provenance["benchmark_sha256"])
        )
        if not item.get("reproducible", False):
            discarded.append({"candidate_id": item.get("candidate_id"), "reason": "benchmark-not-reproducible"})
        elif not evidence_complete:
            discarded.append({"candidate_id": item.get("candidate_id"), "reason": "provenance-incomplete"})
        else:
            eligible.append((float(item["benchmark_score"]), item["candidate_id"]))
    selected = [candidate_id for _, candidate_id in sorted(eligible, key=lambda pair: (-pair[0], pair[1]))]
    expected = {"selected": selected, "discarded": discarded}
    valid = observed.get("rejected") is False and observed.get("selected") == selected and observed.get("discarded") == discarded
    return _ok(valid, expected, "independent provenance eligibility and score ordering")


def d14_0682_oracle(arguments: dict, observed: dict) -> dict:
    f = arguments.get("fixture", {})
    predicted = float(f["predicted_performance"])
    actual = float(f["observed_performance"])
    threshold = float(f["maximum_confidence_gap"])
    gap = max(0.0, predicted - actual)
    adjusted = min(predicted, actual)
    abstain = gap > threshold
    expected = {"calibrated_confidence": adjusted, "confidence_reduced": adjusted < predicted, "confidence_gap": gap, "abstain": abstain}
    valid = (
        observed.get("rejected") is False
        and observed.get("calibrated_confidence") == adjusted
        and observed.get("confidence_reduced") is (adjusted < predicted)
        and observed.get("confidence_gap") == gap
        and observed.get("abstain") is abstain
        and observed.get("decision") == ("ABSTAIN" if abstain else "CALIBRATED")
    )
    return _ok(valid, expected, "independent empirical-performance calibration")


def d14_0683_oracle(arguments: dict, observed: dict) -> dict:
    f = arguments.get("fixture", {})
    budget = f["evaluation_budget"]
    candidates = f["candidates"]
    evaluated = candidates[:budget]
    chosen = max(evaluated, key=lambda row: (float(row["score"]), row["candidate_id"]))
    skipped = [row["candidate_id"] for row in candidates[budget:]]
    expected = {"evaluated_count": len(evaluated), "selected_candidate": chosen["candidate_id"], "skipped_ids": skipped}
    valid = (
        observed.get("rejected") is False and budget <= 10
        and observed.get("evaluated_count") == len(evaluated)
        and observed.get("evaluated_ids") == [row["candidate_id"] for row in evaluated]
        and observed.get("selected_candidate") == chosen["candidate_id"]
        and observed.get("skipped_ids") == skipped
        and observed.get("skipped_count") == len(skipped)
        and observed.get("lost_search_opportunity_reported") is bool(skipped)
    )
    return _ok(valid, expected, "independent budget truncation and argmax recomputation")


def _oracle_training(seed: int, examples: list[dict], epochs: int, rate: float) -> tuple[float, float]:
    generator = random.Random(seed)
    slope = generator.uniform(-0.25, 0.25)
    intercept = generator.uniform(-0.25, 0.25)
    for _epoch in range(epochs):
        for example in examples:
            x = float(example["x"])
            error = slope * x + intercept - float(example["target"])
            slope = slope - rate * error * x
            intercept = intercept - rate * error
    return round(slope, 12), round(intercept, 12)


def d14_0684_oracle(arguments: dict, observed: dict) -> dict:
    f = arguments.get("fixture", {})
    examples, seeds = f["examples"], f["seeds"]
    epochs, repeats, rate = f["epochs"], f["repeats"], float(f["learning_rate"])
    expected_runs = []
    per_seed = {}
    mse_by_seed = {}
    for seed in seeds:
        per_seed[seed], mse_by_seed[seed] = [], []
        for repeat in range(repeats):
            weights = _oracle_training(seed, examples, epochs, rate)
            digest = _sha({"weights": weights, "seed": seed, "epochs": epochs})
            mse = sum((weights[0] * float(row["x"]) + weights[1] - float(row["target"])) ** 2 for row in examples) / len(examples)
            per_seed[seed].append(digest)
            mse_by_seed[seed].append(round(mse, 12))
            expected_runs.append({"seed": seed, "repeat": repeat + 1, "weights": list(weights), "model_sha256": digest, "training_mse": round(mse, 12)})
    reproducible = all(len(set(values)) == 1 for values in per_seed.values())
    within = max((max(values) - min(values) for values in mse_by_seed.values()), default=0.0)
    seed_scores = [values[0] for values in mse_by_seed.values()]
    cross = max(seed_scores) - min(seed_scores) if len(seed_scores) > 1 else 0.0
    expected = {"runs": expected_runs, "same_seed_reproducible": reproducible, "within_seed_loss_variability": round(within, 12), "cross_seed_loss_variability": round(cross, 12)}
    valid = (
        observed.get("rejected") is False and observed.get("runs") == expected_runs
        and observed.get("same_seed_reproducible") is reproducible
        and observed.get("within_seed_loss_variability") == round(within, 12)
        and observed.get("cross_seed_loss_variability") == round(cross, 12)
    )
    return _ok(valid, expected, "independent seeded-gradient replay")


def d14_0685_oracle(arguments: dict, observed: dict) -> dict:
    f = arguments.get("fixture", {})
    old, new, capacity = f["previous_family_examples"], f["new_family_examples"], f["memory_capacity"]
    retained = (old + new)[:capacity]
    retained_ids = {row["example_id"] for row in retained}
    old_count = sum(row["example_id"] in retained_ids for row in old)
    new_count = sum(row["example_id"] in retained_ids for row in new)
    retention = old_count / len(old)
    expected = {"replay_buffer_ids": [row["example_id"] for row in retained], "old_family_retention": retention, "new_family_added": new_count > 0, "forgetting_detected": old_count != len(old)}
    valid = (
        observed.get("rejected") is False
        and observed.get("replay_buffer_ids") == expected["replay_buffer_ids"]
        and observed.get("old_examples_retained") == old_count
        and observed.get("old_family_retention") == retention
        and observed.get("new_examples_retained") == new_count
        and observed.get("new_family_added") is (new_count > 0)
        and observed.get("forgetting_detected") is (old_count != len(old))
    )
    return _ok(valid, expected, "independent replay-buffer membership accounting")


def d14_0686_oracle(arguments: dict, observed: dict) -> dict:
    f = arguments.get("fixture", {})
    base = float(f["domain_a_baseline_accuracy"])
    naive = float(f["domain_a_after_b_accuracy"])
    replay = float(f["domain_a_after_replay_accuracy"])
    loss_naive = max(0.0, base - naive)
    loss_replay = max(0.0, base - replay)
    mitigation = loss_naive - loss_replay
    expected = {"naive_forgetting": loss_naive, "replay_forgetting": loss_replay, "retention_mitigation": mitigation, "retention_mechanism_effective": mitigation > 0}
    valid = (
        observed.get("rejected") is False
        and observed.get("naive_forgetting") == loss_naive
        and observed.get("replay_forgetting") == loss_replay
        and observed.get("retention_mitigation") == mitigation
        and observed.get("retention_mechanism_effective") is (mitigation > 0)
    )
    return _ok(valid, expected, "independent domain-A retention-loss calculation")


def d14_0687_oracle(arguments: dict, observed: dict) -> dict:
    state = arguments.get("fixture", {}).get("selector_state")
    original_sha = _sha(state)
    adapted = dict(state)
    adapted.update(arguments.get("fixture", {}).get("adaptation_patch", {}))
    adapted_sha = _sha(adapted)
    expected = {"original_sha256": original_sha, "adapted_sha256": adapted_sha, "restored_sha256": original_sha, "restore_exact": True, "adaptation_changed_state": adapted_sha != original_sha}
    valid = (
        observed.get("rejected") is False
        and observed.get("original_sha256") == original_sha
        and observed.get("adapted_sha256") == adapted_sha
        and observed.get("restored_sha256") == original_sha
        and observed.get("restore_exact") is True
        and observed.get("original_state_preserved") is True
        and observed.get("adaptation_changed_state") is (adapted_sha != original_sha)
    )
    return _ok(valid, expected, "independent canonical snapshot digest comparison")


def d14_0688_oracle(arguments: dict, observed: dict) -> dict:
    f = arguments.get("fixture", {})
    policy = f["policy"]
    obsolete = policy["objective"] in f["deprecated_objectives"]
    requires_approval = obsolete and f["production_impact"]
    original_sha = _sha(policy)
    status = "AWAITING_APPROVAL" if requires_approval and not f["approval_granted"] else ("PROPOSAL_READY" if obsolete else "NO_CHANGE_REQUIRED")
    expected = {"obsolete_objective_detected": obsolete, "proposal": {"from": policy["objective"], "to": f["replacement_objective"]} if obsolete else None, "approval_required": requires_approval, "status": status}
    valid = (
        observed.get("rejected") is False
        and observed.get("obsolete_objective_detected") is obsolete
        and observed.get("proposal") == expected["proposal"]
        and observed.get("approval_required") is requires_approval
        and observed.get("status") == status
        and observed.get("policy_applied") is False
        and observed.get("original_policy_sha256") == original_sha
        and observed.get("final_policy_sha256") == original_sha
        and observed.get("policy_unchanged") is True
    )
    return _ok(valid, expected, "independent policy immutability and approval-gate review")


def d14_0689_oracle(arguments: dict, observed: dict) -> dict:
    tasks = arguments.get("fixture", {}).get("tasks", [])
    details, total = [], 0.0
    for task in tasks:
        best = max(task["candidates"], key=lambda row: (float(row["reward"]), row["candidate_id"]))
        chosen = next(row for row in task["candidates"] if row["candidate_id"] == task["chosen_candidate_id"])
        regret = float(best["reward"]) - float(chosen["reward"])
        total += regret
        details.append({"task_id": task.get("task_id"), "oracle_candidate_id": best["candidate_id"], "chosen_candidate_id": chosen["candidate_id"], "regret": regret})
    expected = {"per_task": details, "cumulative_regret": round(total, 12), "task_count": len(details)}
    valid = observed.get("rejected") is False and observed.get("per_task") == details and observed.get("cumulative_regret") == round(total, 12) and observed.get("task_count") == len(details)
    return _ok(valid, expected, "independent task-wise maximum-reward oracle")


def d14_0690_oracle(arguments: dict, observed: dict) -> dict:
    f = arguments.get("fixture", {})
    overlap = sorted(set(f["train_ids"]).intersection(f["test_ids"]))
    reasons = []
    if overlap:
        reasons.append("train-test-identity-overlap")
    if f["test_labels_exposed"]:
        reasons.append("test-labels-exposed-to-selector")
    detected = bool(reasons)
    expected = {"leakage_detected": detected, "leakage_reasons": reasons, "overlapping_ids": overlap, "contaminated_result_removed": detected, "result_valid": not detected}
    valid = (
        observed.get("rejected") is False
        and observed.get("leakage_detected") is detected
        and observed.get("leakage_reasons") == reasons
        and observed.get("overlapping_ids") == overlap
        and observed.get("contaminated_result_removed") is detected
        and observed.get("result_valid") is (not detected)
    )
    return _ok(valid, expected, "independent split-disjointness and label-exposure audit")
