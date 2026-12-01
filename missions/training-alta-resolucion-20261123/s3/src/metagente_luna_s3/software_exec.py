"""Deterministic software-algorithm probes for C05 source cases 0121-0123."""
from __future__ import annotations


class DepthLimitReached(Exception):
    def __init__(self, depth: int):
        self.depth = depth


def recursion_depth_probe(case_id: str, variant: str, depth: int, max_depth: int) -> dict:
    if case_id != "MGL5-INF-0121" or variant not in {"normal", "negative", "boundary"}:
        raise ValueError("unsupported recursion-depth probe")
    if isinstance(depth, bool) or isinstance(max_depth, bool) or not isinstance(depth, int) or not isinstance(max_depth, int):
        raise ValueError("depth and max_depth must be integers")
    if depth < 0 or max_depth < 0:
        return {
            "case_id": case_id, "variant": variant, "rejected": True,
            "status": "REJECTED_INVALID_LIMIT", "processed": False,
            "limit_handled": False, "input_integrity": True,
            "uncontrolled_exception": False, "observed_depth": 0, "visited_nodes": 0,
        }
    root = []
    for _ in range(depth):
        root = [root]
    visited = 0

    def visit(node, level: int) -> None:
        nonlocal visited
        if level > max_depth:
            raise DepthLimitReached(level)
        visited += 1
        if isinstance(node, list):
            for child in node:
                visit(child, level + 1)

    try:
        visit(root, 0)
        return {
            "case_id": case_id, "variant": variant, "rejected": False,
            "status": "PROCESSED", "processed": True,
            "limit_handled": False, "input_integrity": True,
            "uncontrolled_exception": False, "observed_depth": depth, "visited_nodes": visited,
        }
    except DepthLimitReached as exc:
        return {
            "case_id": case_id, "variant": variant, "rejected": False,
            "status": "DEPTH_LIMIT_HANDLED", "processed": False,
            "limit_handled": True, "input_integrity": True,
            "uncontrolled_exception": False, "observed_depth": exc.depth, "visited_nodes": visited,
        }


def fibonacci_memoization(case_id: str, variant: str, n: int) -> dict:
    if case_id != "MGL5-INF-0122" or variant not in {"normal", "negative", "boundary"}:
        raise ValueError("unsupported Fibonacci probe")
    if isinstance(n, bool) or not isinstance(n, int) or n < 0 or n > 35:
        return {
            "case_id": case_id, "variant": variant, "rejected": True,
            "reason": "n-out-of-range", "naive_value": None, "memoized_value": None,
            "naive_calls": 0, "memoized_calls": 0, "calls_reduced": False,
        }
    naive_calls = 0

    def naive(k: int) -> int:
        nonlocal naive_calls
        naive_calls += 1
        if k < 2:
            return k
        return naive(k - 1) + naive(k - 2)

    memoized_calls = 0
    cache = {0: 0, 1: 1}

    def memoized(k: int) -> int:
        nonlocal memoized_calls
        if k in cache:
            return cache[k]
        memoized_calls += 1
        cache[k] = memoized(k - 1) + memoized(k - 2)
        return cache[k]

    naive_value = naive(n)
    memoized_value = memoized(n)
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "reason": None, "naive_value": naive_value, "memoized_value": memoized_value,
        "naive_calls": naive_calls, "memoized_calls": memoized_calls,
        "calls_reduced": memoized_calls < naive_calls,
    }


def knapsack_01(case_id: str, variant: str, weights: list[int], values: list[int], capacity: int) -> dict:
    if case_id != "MGL5-INF-0123" or variant not in {"normal", "negative", "boundary"}:
        raise ValueError("unsupported knapsack probe")
    if (not isinstance(weights, list) or not isinstance(values, list)
            or len(weights) != len(values) or not isinstance(capacity, int) or isinstance(capacity, bool)
            or capacity < 0 or any(not isinstance(w, int) or isinstance(w, bool) or w <= 0 for w in weights)
            or any(not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in values)):
        return {
            "case_id": case_id, "variant": variant, "rejected": True,
            "reason": "invalid-knapsack-input", "optimal_value": None,
            "capacity": capacity if isinstance(capacity, int) and not isinstance(capacity, bool) else None,
            "item_count": len(weights) if isinstance(weights, list) else 0,
        }
    dp = [0] * (capacity + 1)
    for weight, value in zip(weights, values):
        for remaining in range(capacity, weight - 1, -1):
            dp[remaining] = max(dp[remaining], dp[remaining - weight] + value)
    return {
        "case_id": case_id, "variant": variant, "rejected": False,
        "reason": None, "optimal_value": dp[capacity],
        "capacity": capacity, "item_count": len(weights),
    }
