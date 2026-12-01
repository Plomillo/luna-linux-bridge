"""Source-bound D14 meta-learning and adaptive-governance operations INF-0661..0670."""
from __future__ import annotations

import hashlib
import json
import math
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
        selected = "A" if variant == "negative" else ("B" if variant == "boundary" else "B")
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
