"""Source-bound, isolated D14 selector operations INF-0651..0660."""
from __future__ import annotations

import hashlib
import json
import math
import sys
import tempfile
from pathlib import Path


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _binary_search(values: list[int] | range, target: int) -> tuple[int | None, int]:
    low, high = 0, len(values) - 1
    comparisons = 0
    while low <= high:
        middle = (low + high) // 2
        comparisons += 1
        if values[middle] == target:
            return middle, comparisons
        if values[middle] < target:
            low = middle + 1
        else:
            high = middle - 1
    return None, comparisons


def _p99(values: list[float]) -> float:
    ordered = sorted(values)
    rank = max(1, math.ceil(0.99 * len(ordered)))
    return ordered[rank - 1]


def _run_case(number: int, variant: str) -> dict:
    if number == 651:
        if variant == "negative":
            values, target = [3, 1, 4, 2], 3
        elif variant == "boundary":
            values, target = [1], 1
        else:
            values, target = [1, 3, 5, 7, 9, 11], 7
        sorted_precondition = all(values[i] <= values[i + 1] for i in range(len(values) - 1))
        strategy = "BINARY_SEARCH" if sorted_precondition else "LINEAR_SCAN"
        found = values.index(target) if strategy == "LINEAR_SCAN" else _binary_search(values, target)[0]
        reference = next((i for i, value in enumerate(values) if value == target), None)
        return {
            "values": values,
            "target": target,
            "sorted_precondition": sorted_precondition,
            "selected_strategy": strategy,
            "selection_reason": "ORDERED_PRECONDITION_VERIFIED" if sorted_precondition else "UNORDERED_INPUT_REQUIRES_LINEAR_SCAN",
            "observed_index": found,
            "reference_index": reference,
            "binary_search_invoked": strategy == "BINARY_SEARCH",
        }

    if number == 652:
        sizes = [10, 10_000, 10_000_000]
        targets = [0, 0, 0] if variant == "boundary" else [0, 5_000, 9_000_000]
        measurements = []
        for size, target in zip(sizes, targets):
            linear_comparisons = target + 1
            _, binary_comparisons = _binary_search(range(size), target)
            costs = {
                "linear_comparisons": linear_comparisons,
                "binary_comparisons": binary_comparisons,
            }
            cost_winner = "LINEAR_SEARCH" if linear_comparisons <= binary_comparisons else "BINARY_SEARCH"
            strategy = (
                ("LINEAR_SEARCH" if size <= 20_000 else "BINARY_SEARCH")
                if variant == "negative" else cost_winner
            )
            measurements.append({
                "n": size,
                "target": target,
                **costs,
                "cost_winner": cost_winner,
                "selected_strategy": strategy,
                "selected_cost": costs["linear_comparisons"] if strategy == "LINEAR_SEARCH" else costs["binary_comparisons"],
                "selection_regression": strategy != cost_winner,
            })
        return {
            "measurements": measurements,
            "cost_metric": "exact_comparison_count",
            "calibration_points": sizes,
            "single_fixed_threshold_used": variant == "negative",
            "fixed_threshold": 20_000 if variant == "negative" else None,
            "decision_uses_measured_cost": variant != "negative",
            "misselected_cases": sum(row["selection_regression"] for row in measurements),
        }

    if number == 653:
        sample = [index for index in range(1024)]
        list_bytes = sys.getsizeof(sample) + sum(sys.getsizeof(value) for value in sample)
        bytes_per_item = math.ceil(list_bytes / len(sample))
        cardinality = 50_000
        estimated_list_bytes = bytes_per_item * cardinality
        budget = (
            estimated_list_bytes - 1 if variant == "negative"
            else estimated_list_bytes if variant == "boundary"
            else estimated_list_bytes * 4
        )
        strategy = "STREAMING_RANGE" if estimated_list_bytes > budget else "IN_MEMORY_LIST"
        return {
            "cardinality": cardinality,
            "sample_count": len(sample),
            "sample_list_bytes": list_bytes,
            "estimated_bytes_per_item": bytes_per_item,
            "estimated_list_bytes": estimated_list_bytes,
            "memory_budget_bytes": budget,
            "selected_strategy": strategy,
            "budget_satisfied": strategy == "STREAMING_RANGE" or estimated_list_bytes <= budget,
            "estimate_method": "measured_shallow_list_plus_element_sizes",
        }

    if number == 654:
        tolerance = 1e-6 if variant == "negative" else (0.0 if variant == "boundary" else 0.1)
        approximation = 1.0
        iterations = 1
        for _ in range(iterations):
            approximation = 0.5 * (approximation + 2.0 / approximation)
        exact = math.sqrt(2.0)
        error = abs(approximation - exact)
        approximate_allowed = error <= tolerance
        return {
            "exact_value": exact,
            "approximate_value": approximation,
            "approximation_iterations": iterations,
            "absolute_error": error,
            "maximum_error": tolerance,
            "selected_method": "APPROXIMATE_NEWTON" if approximate_allowed else "EXACT_SQRT",
            "selected_error": error if approximate_allowed else 0.0,
            "tolerance_respected": approximate_allowed or tolerance == 0.0,
        }

    if number == 655:
        method_a = [1.0] * 98 + [200.0] * 2
        method_b = [5.0] * 100
        budget = 4.0 if variant == "negative" else (5.0 if variant == "boundary" else 10.0)
        summaries = {
            "A": {"mean_ms": sum(method_a) / len(method_a), "p99_ms": _p99(method_a)},
            "B": {"mean_ms": sum(method_b) / len(method_b), "p99_ms": _p99(method_b)},
        }
        feasible = [name for name, metrics in summaries.items() if metrics["p99_ms"] <= budget]
        chosen = min(feasible, key=lambda name: summaries[name]["p99_ms"]) if feasible else None
        return {
            "samples_per_method": 100,
            "methods": summaries,
            "mean_only_winner": min(summaries, key=lambda name: summaries[name]["mean_ms"]),
            "latency_budget_ms": budget,
            "p99_feasible_methods": feasible,
            "selected_method": chosen,
            "selection_metric": "p99_ms",
            "tail_latency_considered": True,
        }

    if number == 656:
        samples = {"A": [11.0, 12.0, 13.0], "B": [9.0, 10.0, 11.0]}
        budget = 10.0 if variant == "negative" else (11.0 if variant == "boundary" else 20.0)
        measurements = {}
        for name, readings in samples.items():
            mean = sum(readings) / len(readings)
            uncertainty = max(abs(value - mean) for value in readings)
            measurements[name] = {
                "normalized_mj_per_operation": mean,
                "uncertainty_mj": uncertainty,
                "upper_bound_mj": mean + uncertainty,
                "sample_count": len(readings),
            }
        feasible = [name for name, metrics in measurements.items() if metrics["upper_bound_mj"] <= budget]
        selected = min(feasible, key=lambda name: measurements[name]["upper_bound_mj"]) if feasible else None
        return {
            "measurement_source": "fixture_calibrated_energy_counter",
            "hardware_counter_claimed": False,
            "normalization": "mJ_per_operation",
            "budget_mj_per_operation": budget,
            "measurements": measurements,
            "selected_method": selected,
            "uncertainty_used_in_selection": True,
        }

    if number == 657:
        training_sizes = list(range(1, 37)) if variant == "boundary" else list(range(1, 61))
        training_labels = ["BINARY" if size >= 36 else "LINEAR" for size in training_sizes]
        test_sizes = list(range(22, 36)) + list(range(70, 86))
        test_labels = ["BINARY" if size >= 36 else "LINEAR" for size in test_sizes]
        fit_sizes = training_sizes + (test_sizes if variant == "negative" else [])
        fit_labels = training_labels + (test_labels if variant == "negative" else [])
        candidate_thresholds = range(1, 87)
        threshold_scores = []
        for threshold in candidate_thresholds:
            correct = sum(
                ("BINARY" if size >= threshold else "LINEAR") == label
                for size, label in zip(fit_sizes, fit_labels)
            )
            threshold_scores.append((correct, threshold))
        learned_threshold = max(threshold_scores, key=lambda item: (item[0], -item[1]))[1]
        baseline_threshold = 20
        test_predictions = [
            "BINARY" if size >= learned_threshold else "LINEAR"
            for size in test_sizes
        ]
        accuracy = sum(prediction == label for prediction, label in zip(test_predictions, test_labels)) / len(test_labels)
        baseline_predictions = ["BINARY" if size >= baseline_threshold else "LINEAR" for size in test_sizes]
        baseline_accuracy = sum(
            prediction == label for prediction, label in zip(baseline_predictions, test_labels)
        ) / len(test_labels)
        return {
            "train_count": len(training_sizes),
            "fit_count": len(fit_sizes),
            "test_count": len(test_sizes),
            "learned_threshold": learned_threshold,
            "baseline_threshold": baseline_threshold,
            "threshold_frozen_before_test": variant != "negative",
            "test_labels_used_during_fit": len(fit_sizes) > len(training_sizes),
            "leakage_detected": len(fit_sizes) > len(training_sizes),
            "test_evaluation_eligible": len(fit_sizes) == len(training_sizes),
            "test_accuracy": accuracy,
            "baseline_accuracy": baseline_accuracy,
            "beats_baseline": accuracy > baseline_accuracy,
            "test_predictions": test_predictions,
        }

    if number == 658:
        values = [1, 2, 2, 2, 3] if variant == "boundary" else [3, 1, 2, 2, 2, 4]
        reference = sorted(values)
        candidate = sorted(set(values))
        degenerate = len(values) != len(set(values))
        candidate_failed = candidate != reference
        cache_enabled = variant != "negative"
        counterexample = {
            "input": values,
            "expected": reference,
            "observed": candidate,
            "reason": "DUPLICATES_DROPPED" if candidate_failed else None,
        } if candidate_failed else None
        fallback = sorted(values) if candidate_failed else candidate
        return {
            "input": values,
            "degenerate_input": degenerate,
            "candidate_strategy": "DEDUPLICATING_SORT",
            "candidate_output": candidate,
            "candidate_failed": candidate_failed,
            "counterexample_preserved": counterexample is not None,
            "counterexample": counterexample,
            "failed_strategy_cached": cache_enabled and candidate_failed,
            "candidate_retried": not cache_enabled and candidate_failed,
            "selected_fallback": "STABLE_SORT" if candidate_failed else "DEDUPLICATING_SORT",
            "final_output": fallback,
            "reference_output": reference,
        }

    if number == 659:
        vector = [1, 3, 5, 7, 9]
        linked_values = (
            [7] if variant == "boundary"
            else ([1, 3, 4, 7, 9] if variant == "negative" else [1, 3, 5, 7, 9])
        )
        nodes = [
            {"value": value, "next": index + 1 if index + 1 < len(linked_values) else None}
            for index, value in enumerate(linked_values)
        ]
        target = 7
        vector_strategy = "BINARY_SEARCH"
        random_access = False
        transfer_requested = variant == "negative"
        transfer_allowed = random_access and linked_values == sorted(linked_values)
        selected = "LINEAR_LINKED_TRAVERSAL"
        transfer_rejected = transfer_requested and not transfer_allowed
        cursor = 0 if nodes else None
        index = None
        visited = 0
        while cursor is not None:
            node = nodes[cursor]
            visited += 1
            if node["value"] == target:
                index = visited - 1
                break
            cursor = node["next"]
        return {
            "training_structure": "SORTED_VECTOR",
            "training_strategy": vector_strategy,
            "evaluation_structure": "LINKED_LIST",
            "linked_nodes": nodes,
            "linked_node_count": len(nodes),
            "visited_nodes": visited,
            "random_access_available": random_access,
            "transfer_requested": transfer_requested,
            "transfer_allowed": transfer_allowed,
            "transfer_rejected": transfer_rejected,
            "selected_strategy": selected,
            "target": target,
            "observed_index": index,
            "preconditions_revalidated": True,
        }

    if number == 660:
        intervals = {"A": [4.0, 6.0], "B": [5.0, 7.0]}
        if variant == "boundary":
            intervals = {"A": [4.0, 5.0], "B": [5.0, 6.0]}
        overlap = max(intervals["A"][0], intervals["B"][0]) <= min(intervals["A"][1], intervals["B"][1])
        confidence_overlap = overlap
        forced = variant == "negative"
        decision = "A" if forced else ("INCONCLUSIVE" if confidence_overlap else "B")
        return {
            "confidence_intervals": intervals,
            "intervals_overlap": confidence_overlap,
            "forced_winner": forced,
            "selected_method": decision,
            "uncertainty_communicated": not forced,
            "uncertainty_violation_detected": forced and confidence_overlap,
            "additional_experiment_requested": not forced and confidence_overlap,
            "point_estimates": {"A": sum(intervals["A"]) / 2, "B": sum(intervals["B"]) / 2},
        }

    raise ValueError(f"unsupported D14 selector case: {number}")


def d14_selector_probe(
    case_id: str,
    variant: str,
    fixture: dict,
    *,
    expected_case_id: str,
) -> dict:
    if case_id != expected_case_id:
        return {"rejected": True, "reason": "capability_case_mismatch"}
    number = int(expected_case_id[-4:])
    if variant not in {"normal", "negative", "boundary"}:
        return {"rejected": True, "reason": "unknown_variant"}
    if not isinstance(fixture, dict) or fixture.get("seed") != number:
        return {"rejected": True, "reason": "fixture_seed_mismatch"}
    artifact = _run_case(number, variant)
    payload = _canonical(artifact)
    with tempfile.TemporaryDirectory(prefix=f"c05-d14-selector-{number:04d}-") as directory:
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


def selector_preconditions_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_selector_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0651")


def selector_size_cost_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_selector_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0652")


def selector_memory_budget_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_selector_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0653")


def selector_exactness_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_selector_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0654")


def selector_tail_latency_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_selector_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0655")


def selector_energy_budget_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_selector_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0656")


def selector_learned_threshold_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_selector_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0657")


def selector_failure_memory_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_selector_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0658")


def selector_transfer_preconditions_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_selector_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0659")


def selector_uncertainty_exec(case_id: str, variant: str, fixture: dict) -> dict:
    return d14_selector_probe(case_id, variant, fixture, expected_case_id="MGL5-INF-0660")
