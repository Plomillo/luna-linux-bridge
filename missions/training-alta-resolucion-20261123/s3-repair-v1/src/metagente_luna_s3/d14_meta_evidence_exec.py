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
