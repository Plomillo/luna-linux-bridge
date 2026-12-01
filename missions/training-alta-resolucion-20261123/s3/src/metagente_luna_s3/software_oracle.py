"""Independent reference algorithms for C05 software-algorithm probes."""
from __future__ import annotations

from itertools import product


def recursion_depth_oracle(arguments: dict, observed: dict) -> dict:
    depth, limit, variant = arguments["depth"], arguments["max_depth"], arguments["variant"]
    if limit < 0 or depth < 0:
        ok = observed.get("rejected") is True and observed.get("status") == "REJECTED_INVALID_LIMIT"
    elif depth <= limit:
        ok = (
            observed.get("processed") is True and observed.get("limit_handled") is False
            and observed.get("observed_depth") == depth and observed.get("input_integrity") is True
            and observed.get("uncontrolled_exception") is False
        )
    else:
        ok = (
            observed.get("processed") is False and observed.get("limit_handled") is True
            and observed.get("observed_depth") == limit + 1 and observed.get("input_integrity") is True
            and observed.get("uncontrolled_exception") is False
        )
    return {"ok": ok, "method": "independent-depth-boundary-recomputation", "expected_depth": depth, "max_depth": limit}


def fibonacci_oracle(arguments: dict, observed: dict) -> dict:
    n, variant = arguments["n"], arguments["variant"]
    if n < 0 or n > 35:
        ok = observed.get("rejected") is True and observed.get("reason") == "n-out-of-range"
        return {"ok": ok, "method": "independent-input-boundary-check"}
    values = [0, 1]
    for _ in range(2, n + 1):
        values.append(values[-1] + values[-2])
    expected = values[n]
    naive_calls = 1 if n < 2 else 1
    if n >= 2:
        counts = [1, 1]
        for _ in range(2, n + 1):
            counts.append(1 + counts[-1] + counts[-2])
        naive_calls = counts[n]
    memo_calls = max(0, n - 1)
    ok = (
        observed.get("rejected") is False
        and observed.get("naive_value") == expected
        and observed.get("memoized_value") == expected
        and observed.get("naive_calls") == naive_calls
        and observed.get("memoized_calls") == memo_calls
        and observed.get("calls_reduced") is (memo_calls < naive_calls)
    )
    return {"ok": ok, "method": "bottom-up-fibonacci-and-recurrence-call-count", "expected_value": expected}


def knapsack_oracle(arguments: dict, observed: dict) -> dict:
    weights, values, capacity = arguments["weights"], arguments["values"], arguments["capacity"]
    invalid = (
        len(weights) != len(values) or capacity < 0
        or any(not isinstance(w, int) or isinstance(w, bool) or w <= 0 for w in weights)
        or any(not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in values)
    )
    if invalid:
        ok = observed.get("rejected") is True and observed.get("reason") == "invalid-knapsack-input"
        return {"ok": ok, "method": "independent-input-domain-check"}
    optimum = 0
    for selection in product((0, 1), repeat=len(weights)):
        total_weight = sum(w for w, take in zip(weights, selection) if take)
        total_value = sum(v for v, take in zip(values, selection) if take)
        if total_weight <= capacity:
            optimum = max(optimum, total_value)
    ok = observed.get("rejected") is False and observed.get("optimal_value") == optimum
    return {"ok": ok, "method": "exhaustive-subset-enumeration", "expected_optimal_value": optimum}
