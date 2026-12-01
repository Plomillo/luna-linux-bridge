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
    if (not 661 <= number <= 670 or variant not in {"normal", "negative", "boundary"}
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
