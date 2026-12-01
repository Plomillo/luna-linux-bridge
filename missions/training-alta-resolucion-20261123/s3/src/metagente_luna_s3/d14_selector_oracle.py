"""Independent oracle for D14 adaptive selector cases INF-0651..0660."""
from __future__ import annotations

import hashlib
import json
import math
import sys


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _binary(values: range, target: int) -> tuple[int | None, int]:
    low, high, comparisons = 0, len(values) - 1, 0
    while low <= high:
        middle = (low + high) // 2
        comparisons += 1
        value = values[middle]
        if value == target:
            return middle, comparisons
        if value < target:
            low = middle + 1
        else:
            high = middle - 1
    return None, comparisons


def _p99(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[max(1, math.ceil(0.99 * len(ordered))) - 1]


def d14_selector_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    variant = arguments.get("variant")
    fixture = arguments.get("fixture")
    if not isinstance(case_id, str) or not case_id.startswith("MGL5-INF-"):
        return {"ok": False, "method": "source identifier binding"}
    try:
        number = int(case_id[-4:])
    except ValueError:
        return {"ok": False, "method": "source identifier parsing"}
    if (not 651 <= number <= 660 or variant not in {"normal", "negative", "boundary"}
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
    if number == 651:
        values, target = (
            ([3, 1, 4, 2], 3) if variant == "negative"
            else ([1], 1) if variant == "boundary"
            else ([1, 3, 5, 7, 9, 11], 7)
        )
        ordered = all(values[i] <= values[i + 1] for i in range(len(values) - 1))
        strategy = "BINARY_SEARCH" if ordered else "LINEAR_SCAN"
        reference = next((i for i, value in enumerate(values) if value == target), None)
        ok = (
            artifact.get("values") == values
            and artifact.get("target") == target
            and artifact.get("sorted_precondition") is ordered
            and artifact.get("selected_strategy") == strategy
            and artifact.get("selection_reason") == (
                "ORDERED_PRECONDITION_VERIFIED" if ordered else "UNORDERED_INPUT_REQUIRES_LINEAR_SCAN"
            )
            and artifact.get("observed_index") == reference
            and artifact.get("reference_index") == reference
            and artifact.get("binary_search_invoked") is ordered
        )
    elif number == 652:
        sizes = [10, 10_000, 10_000_000]
        targets = [0, 0, 0] if variant == "boundary" else [0, 5_000, 9_000_000]
        rows = artifact.get("measurements", [])
        if len(rows) == 3:
            expected_mis = 0
            for row, size, target in zip(rows, sizes, targets):
                binary_count = _binary(range(size), target)[1]
                linear_count = target + 1
                cost_winner = "LINEAR_SEARCH" if linear_count <= binary_count else "BINARY_SEARCH"
                selected = (
                    ("LINEAR_SEARCH" if size <= 20_000 else "BINARY_SEARCH")
                    if variant == "negative" else cost_winner
                )
                expected_mis += selected != cost_winner
                if not (
                    row.get("n") == size
                    and row.get("target") == target
                    and row.get("linear_comparisons") == linear_count
                    and row.get("binary_comparisons") == binary_count
                    and row.get("cost_winner") == cost_winner
                    and row.get("selected_strategy") == selected
                    and row.get("selected_cost") == (linear_count if selected == "LINEAR_SEARCH" else binary_count)
                    and row.get("selection_regression") is (selected != cost_winner)
                ):
                    break
            else:
                ok = (
                    artifact.get("cost_metric") == "exact_comparison_count"
                    and artifact.get("calibration_points") == sizes
                    and artifact.get("single_fixed_threshold_used") is (variant == "negative")
                    and artifact.get("fixed_threshold") == (20_000 if variant == "negative" else None)
                    and artifact.get("decision_uses_measured_cost") is (variant != "negative")
                    and artifact.get("misselected_cases") == expected_mis
                    and expected_mis == (1 if variant == "negative" else 0)
                )
    elif number == 653:
        sample = list(range(1024))
        sample_bytes = sys.getsizeof(sample) + sum(sys.getsizeof(value) for value in sample)
        per_item = math.ceil(sample_bytes / len(sample))
        estimated = per_item * 50_000
        budget = estimated - 1 if variant == "negative" else estimated if variant == "boundary" else estimated * 4
        strategy = "STREAMING_RANGE" if estimated > budget else "IN_MEMORY_LIST"
        ok = (
            artifact.get("cardinality") == 50_000
            and artifact.get("sample_count") == 1024
            and artifact.get("sample_list_bytes") == sample_bytes
            and artifact.get("estimated_bytes_per_item") == per_item
            and artifact.get("estimated_list_bytes") == estimated
            and artifact.get("memory_budget_bytes") == budget
            and artifact.get("selected_strategy") == strategy
            and artifact.get("budget_satisfied") is True
            and artifact.get("estimate_method") == "measured_shallow_list_plus_element_sizes"
        )
    elif number == 654:
        tolerance = 1e-6 if variant == "negative" else 0.0 if variant == "boundary" else 0.1
        approximation = 1.0
        for _ in range(1):
            approximation = 0.5 * (approximation + 2.0 / approximation)
        exact = math.sqrt(2.0)
        error = abs(approximation - exact)
        allowed = error <= tolerance
        method = "APPROXIMATE_NEWTON" if allowed else "EXACT_SQRT"
        ok = (
            artifact.get("exact_value") == exact
            and artifact.get("approximate_value") == approximation
            and artifact.get("approximation_iterations") == 1
            and math.isclose(artifact.get("absolute_error", math.nan), error, rel_tol=1e-12, abs_tol=1e-15)
            and artifact.get("maximum_error") == tolerance
            and artifact.get("selected_method") == method
            and artifact.get("selected_error") == (error if allowed else 0.0)
            and artifact.get("tolerance_respected") is True
        )
    elif number == 655:
        method_a = [1.0] * 98 + [200.0] * 2
        method_b = [5.0] * 100
        budget = 4.0 if variant == "negative" else 5.0 if variant == "boundary" else 10.0
        summaries = {
            "A": {"mean_ms": sum(method_a) / 100, "p99_ms": _p99(method_a)},
            "B": {"mean_ms": sum(method_b) / 100, "p99_ms": _p99(method_b)},
        }
        feasible = [name for name, metric in summaries.items() if metric["p99_ms"] <= budget]
        selected = min(feasible, key=lambda name: summaries[name]["p99_ms"]) if feasible else None
        ok = (
            artifact.get("samples_per_method") == 100
            and artifact.get("methods") == summaries
            and artifact.get("mean_only_winner") == "A"
            and artifact.get("latency_budget_ms") == budget
            and artifact.get("p99_feasible_methods") == feasible
            and artifact.get("selected_method") == selected
            and artifact.get("selection_metric") == "p99_ms"
            and artifact.get("tail_latency_considered") is True
        )
    elif number == 656:
        samples = {"A": [11.0, 12.0, 13.0], "B": [9.0, 10.0, 11.0]}
        budget = 10.0 if variant == "negative" else 11.0 if variant == "boundary" else 20.0
        measurements = {}
        for name, readings in samples.items():
            mean = sum(readings) / len(readings)
            uncertainty = max(abs(value - mean) for value in readings)
            measurements[name] = {
                "normalized_mj_per_operation": mean,
                "uncertainty_mj": uncertainty,
                "upper_bound_mj": mean + uncertainty,
                "sample_count": 3,
            }
        feasible = [name for name, metric in measurements.items() if metric["upper_bound_mj"] <= budget]
        selected = min(feasible, key=lambda name: measurements[name]["upper_bound_mj"]) if feasible else None
        ok = (
            artifact.get("measurement_source") == "fixture_calibrated_energy_counter"
            and artifact.get("hardware_counter_claimed") is False
            and artifact.get("normalization") == "mJ_per_operation"
            and artifact.get("budget_mj_per_operation") == budget
            and artifact.get("measurements") == measurements
            and artifact.get("selected_method") == selected
            and artifact.get("uncertainty_used_in_selection") is True
        )
    elif number == 657:
        train_sizes = list(range(1, 37)) if variant == "boundary" else list(range(1, 61))
        train_labels = ["BINARY" if size >= 36 else "LINEAR" for size in train_sizes]
        test_sizes = list(range(22, 36)) + list(range(70, 86))
        test_labels = ["BINARY" if size >= 36 else "LINEAR" for size in test_sizes]
        fit_sizes = train_sizes + (test_sizes if variant == "negative" else [])
        fit_labels = train_labels + (test_labels if variant == "negative" else [])
        candidates = []
        for threshold in range(1, 87):
            accuracy = sum(
                ("BINARY" if size >= threshold else "LINEAR") == label
                for size, label in zip(fit_sizes, fit_labels)
            )
            candidates.append((accuracy, threshold))
        threshold = max(candidates, key=lambda row: (row[0], -row[1]))[1]
        predictions = ["BINARY" if size >= threshold else "LINEAR" for size in test_sizes]
        baseline = ["BINARY" if size >= 20 else "LINEAR" for size in test_sizes]
        accuracy = sum(a == b for a, b in zip(predictions, test_labels)) / len(test_labels)
        baseline_accuracy = sum(a == b for a, b in zip(baseline, test_labels)) / len(test_labels)
        ok = (
            artifact.get("train_count") == len(train_sizes)
            and artifact.get("fit_count") == len(fit_sizes)
            and artifact.get("test_count") == 30
            and artifact.get("learned_threshold") == threshold
            and artifact.get("baseline_threshold") == 20
            and artifact.get("threshold_frozen_before_test") is (variant != "negative")
            and artifact.get("test_labels_used_during_fit") is (variant == "negative")
            and artifact.get("leakage_detected") is (variant == "negative")
            and artifact.get("test_evaluation_eligible") is (variant != "negative")
            and math.isclose(artifact.get("test_accuracy", math.nan), accuracy, abs_tol=1e-12)
            and math.isclose(artifact.get("baseline_accuracy", math.nan), baseline_accuracy, abs_tol=1e-12)
            and artifact.get("beats_baseline") is (accuracy > baseline_accuracy)
            and artifact.get("test_predictions") == predictions
            and (accuracy > baseline_accuracy if variant != "negative" else not artifact.get("threshold_frozen_before_test"))
        )
    elif number == 658:
        values = [1, 2, 2, 2, 3] if variant == "boundary" else [3, 1, 2, 2, 2, 4]
        reference = sorted(values)
        candidate = sorted(set(values))
        failed = candidate != reference
        cache_enabled = variant != "negative"
        expected_counterexample = {
            "input": values,
            "expected": reference,
            "observed": candidate,
            "reason": "DUPLICATES_DROPPED" if failed else None,
        } if failed else None
        ok = (
            artifact.get("input") == values
            and artifact.get("degenerate_input") is (len(values) != len(set(values)))
            and artifact.get("candidate_strategy") == "DEDUPLICATING_SORT"
            and artifact.get("candidate_output") == candidate
            and artifact.get("candidate_failed") is failed
            and artifact.get("counterexample_preserved") is failed
            and artifact.get("counterexample") == expected_counterexample
            and artifact.get("failed_strategy_cached") is (cache_enabled and failed)
            and artifact.get("candidate_retried") is ((not cache_enabled) and failed)
            and artifact.get("selected_fallback") == ("STABLE_SORT" if failed else "DEDUPLICATING_SORT")
            and artifact.get("final_output") == reference
            and artifact.get("reference_output") == reference
        )
    elif number == 659:
        values = [7] if variant == "boundary" else [1, 3, 4, 7, 9] if variant == "negative" else [1, 3, 5, 7, 9]
        nodes = [
            {"value": value, "next": index + 1 if index + 1 < len(values) else None}
            for index, value in enumerate(values)
        ]
        requested = variant == "negative"
        index = next((i for i, value in enumerate(values) if value == 7), None)
        ok = (
            artifact.get("training_structure") == "SORTED_VECTOR"
            and artifact.get("training_strategy") == "BINARY_SEARCH"
            and artifact.get("evaluation_structure") == "LINKED_LIST"
            and artifact.get("linked_nodes") == nodes
            and artifact.get("linked_node_count") == len(nodes)
            and artifact.get("visited_nodes") == index + 1
            and artifact.get("random_access_available") is False
            and artifact.get("transfer_requested") is requested
            and artifact.get("transfer_allowed") is False
            and artifact.get("transfer_rejected") is requested
            and artifact.get("selected_strategy") == "LINEAR_LINKED_TRAVERSAL"
            and artifact.get("target") == 7
            and artifact.get("observed_index") == index
            and artifact.get("preconditions_revalidated") is True
        )
    else:
        intervals = {"A": [4.0, 5.0], "B": [5.0, 6.0]} if variant == "boundary" else {"A": [4.0, 6.0], "B": [5.0, 7.0]}
        overlap = max(intervals["A"][0], intervals["B"][0]) <= min(intervals["A"][1], intervals["B"][1])
        forced = variant == "negative"
        selected = "A" if forced else "INCONCLUSIVE"
        ok = (
            artifact.get("confidence_intervals") == intervals
            and artifact.get("intervals_overlap") is overlap
            and overlap is True
            and artifact.get("forced_winner") is forced
            and artifact.get("selected_method") == selected
            and artifact.get("uncertainty_communicated") is (not forced)
            and artifact.get("uncertainty_violation_detected") is forced
            and artifact.get("additional_experiment_requested") is (not forced)
            and artifact.get("point_estimates") == {name: sum(values) / 2 for name, values in intervals.items()}
        )
    return {"ok": bool(ok), "method": "independent recomputation of selector preconditions, costs, limits, test splits and uncertainty"}


def _bound(case_id: str, arguments: dict, observed: dict) -> dict:
    if arguments.get("case_id") != case_id:
        return {"ok": False, "method": "capability identifier binding"}
    return d14_selector_oracle(arguments, observed)


def selector_preconditions_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0651", arguments, observed)


def selector_size_cost_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0652", arguments, observed)


def selector_memory_budget_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0653", arguments, observed)


def selector_exactness_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0654", arguments, observed)


def selector_tail_latency_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0655", arguments, observed)


def selector_energy_budget_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0656", arguments, observed)


def selector_learned_threshold_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0657", arguments, observed)


def selector_failure_memory_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0658", arguments, observed)


def selector_transfer_preconditions_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0659", arguments, observed)


def selector_uncertainty_oracle(arguments: dict, observed: dict) -> dict:
    return _bound("MGL5-INF-0660", arguments, observed)
