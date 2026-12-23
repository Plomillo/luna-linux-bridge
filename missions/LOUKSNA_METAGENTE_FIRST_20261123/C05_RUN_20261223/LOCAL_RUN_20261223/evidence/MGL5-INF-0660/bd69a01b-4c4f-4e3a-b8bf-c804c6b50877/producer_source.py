"""Bounded, deterministic D14 adaptive-selector cases 0651-0660."""
from __future__ import annotations

import math

CASE_IDS = {f"MGL5-INF-{n:04d}" for n in range(651, 661)}


def _reject(case_id: str, variant: str, reason: str) -> dict:
    return {"case_id": case_id, "variant": variant, "rejected": True, "reason": reason}


def _valid(case_id: str, variant: str, fixture: dict) -> bool:
    return case_id in CASE_IDS and variant in {"normal", "negative", "boundary"} and isinstance(fixture, dict)


def run(case_id: str, variant: str, fixture: dict) -> dict:
    if not _valid(case_id, variant, fixture):
        return _reject(case_id, variant, "invalid-case-or-fixture")
    try:
        if case_id == "MGL5-INF-0651":
            ordered = fixture.get("ordered")
            values = fixture.get("values")
            target = fixture.get("target")
            if not isinstance(values, list) or not values or not isinstance(target, int) or not isinstance(ordered, bool):
                return _reject(case_id, variant, "invalid-search-fixture")
            actual_order = all(values[i] <= values[i + 1] for i in range(len(values) - 1))
            if ordered and not actual_order:
                return _reject(case_id, variant, "order-precondition-false")
            method = "binary" if ordered and actual_order else "linear"
            found = target in values
            index = values.index(target) if found else -1
            return {"case_id": case_id, "variant": variant, "rejected": False, "method": method, "found": found, "index": index, "precondition": actual_order}
        if case_id == "MGL5-INF-0652":
            rows = fixture.get("measurements")
            if not isinstance(rows, list) or not rows or not fixture.get("calibrated", False):
                return _reject(case_id, variant, "missing-calibration")
            decisions = []
            for row in rows:
                if not isinstance(row, dict) or not isinstance(row.get("size"), int) or row["size"] < 1:
                    return _reject(case_id, variant, "invalid-measurement")
                if not all(isinstance(row.get(k), (int, float)) and math.isfinite(row[k]) and row[k] >= 0 for k in ("linear_cost", "binary_cost")):
                    return _reject(case_id, variant, "invalid-cost")
                decisions.append({"size": row["size"], "method": "binary" if row["binary_cost"] < row["linear_cost"] else "linear", "cost": min(row["binary_cost"], row["linear_cost"])})
            return {"case_id": case_id, "variant": variant, "rejected": False, "calibrated": True, "decisions": decisions, "threshold": None}
        if case_id == "MGL5-INF-0653":
            budget = fixture.get("memory_budget")
            choices = fixture.get("strategies")
            if not isinstance(budget, (int, float)) or budget <= 0 or not isinstance(choices, list) or not choices:
                return _reject(case_id, variant, "invalid-memory-fixture")
            feasible = [c for c in choices if isinstance(c, dict) and isinstance(c.get("memory"), (int, float)) and isinstance(c.get("time"), (int, float)) and c["memory"] <= budget]
            if not feasible:
                return _reject(case_id, variant, "no-memory-feasible-strategy")
            selected = min(feasible, key=lambda c: (c["time"], c["memory"], c["name"]))
            return {"case_id": case_id, "variant": variant, "rejected": False, "selected": selected["name"], "memory": selected["memory"], "time": selected["time"], "feasible": sorted(c["name"] for c in feasible)}
        if case_id == "MGL5-INF-0654":
            tolerance = fixture.get("max_error")
            exact = fixture.get("exact")
            approximate = fixture.get("approximate")
            if not isinstance(tolerance, (int, float)) or tolerance < 0 or not isinstance(exact, dict) or not isinstance(approximate, dict):
                return _reject(case_id, variant, "invalid-accuracy-fixture")
            error = approximate.get("error")
            if not isinstance(error, (int, float)) or not math.isfinite(error) or error < 0 or not isinstance(exact.get("cost"), (int, float)):
                return _reject(case_id, variant, "invalid-method-metrics")
            method = "approximate" if error <= tolerance and approximate.get("cost", math.inf) < exact["cost"] else "exact"
            return {"case_id": case_id, "variant": variant, "rejected": False, "method": method, "error": error, "within_tolerance": error <= tolerance}
        if case_id == "MGL5-INF-0655":
            deadline = fixture.get("deadline_ms")
            methods = fixture.get("methods")
            if not isinstance(deadline, (int, float)) or deadline <= 0 or not isinstance(methods, list) or not methods:
                return _reject(case_id, variant, "invalid-latency-fixture")
            feasible = [m for m in methods if isinstance(m, dict) and isinstance(m.get("p95_ms"), (int, float)) and isinstance(m.get("p99_ms"), (int, float)) and m["p99_ms"] <= deadline]
            if not feasible:
                return _reject(case_id, variant, "no-tail-latency-feasible-method")
            selected = min(feasible, key=lambda m: (m["p99_ms"], m["p95_ms"], m["name"]))
            return {"case_id": case_id, "variant": variant, "rejected": False, "selected": selected["name"], "p95_ms": selected["p95_ms"], "p99_ms": selected["p99_ms"], "deadline_ms": deadline}
        if case_id == "MGL5-INF-0656":
            budget = fixture.get("energy_budget_mj")
            methods = fixture.get("measurements")
            if not isinstance(budget, (int, float)) or budget <= 0 or not isinstance(methods, list) or not methods:
                return _reject(case_id, variant, "invalid-energy-fixture")
            normalized = []
            for m in methods:
                if not isinstance(m, dict) or not isinstance(m.get("energy_mj"), (int, float)) or not isinstance(m.get("operations"), int) or m["operations"] <= 0 or not isinstance(m.get("unit"), str):
                    return _reject(case_id, variant, "invalid-energy-measurement")
                if m["unit"] != "mJ":
                    return _reject(case_id, variant, "energy-unit-mismatch")
                normalized.append({"name": m["name"], "per_operation_mj": m["energy_mj"] / m["operations"], "uncertainty": m.get("uncertainty", 0)})
            feasible = [m for m in normalized if m["per_operation_mj"] <= budget]
            if not feasible:
                return _reject(case_id, variant, "energy-budget-exceeded")
            selected = min(feasible, key=lambda m: (m["per_operation_mj"], m["name"]))
            return {"case_id": case_id, "variant": variant, "rejected": False, "selected": selected["name"], "normalized": normalized, "uncertainty_recorded": True}
        if case_id == "MGL5-INF-0657":
            train, test = fixture.get("train"), fixture.get("test")
            candidates, baseline = fixture.get("candidate_thresholds"), fixture.get("baseline_threshold")
            if not isinstance(train, list) or len(train) < 4 or not isinstance(test, list) or not test or not isinstance(candidates, list) or not candidates or not isinstance(baseline, (int, float)):
                return _reject(case_id, variant, "invalid-calibration-split")
            if fixture.get("split_id") in fixture.get("test_seen_during_training", []):
                return _reject(case_id, variant, "test-leakage")
            def error(rows, threshold):
                return sum(int(row["size"] >= threshold) != int(row["time"] <= row["target"]) for row in rows)
            threshold = min(candidates, key=lambda t: (error(train, t), t))
            train_error, test_error, base_error = error(train, threshold), error(test, threshold), error(test, baseline)
            return {"case_id": case_id, "variant": variant, "rejected": False, "threshold": threshold, "train_error": train_error, "test_error": test_error, "baseline_test_error": base_error, "test_used_for_fit": False, "improved": test_error < base_error}
        if case_id == "MGL5-INF-0658":
            failed = fixture.get("failed_strategy")
            condition, counterexample = fixture.get("condition"), fixture.get("counterexample")
            if not isinstance(failed, str) or not failed or not isinstance(condition, str) or not condition or not isinstance(counterexample, dict) or not counterexample or not isinstance(fixture.get("repeat_condition"), str) or not fixture["repeat_condition"]:
                return _reject(case_id, variant, "failure-record-incomplete")
            cache = [{"strategy": failed, "condition": condition, "counterexample": counterexample}]
            repeated = fixture.get("repeat_condition")
            retry = not any(item["strategy"] == failed and item["condition"] == repeated for item in cache)
            return {"case_id": case_id, "variant": variant, "rejected": False, "retry_allowed": retry, "failure_cache": cache, "counterexample_preserved": cache[0]["counterexample"] == counterexample}
        if case_id == "MGL5-INF-0659":
            source, target, preconditions = fixture.get("source_structure"), fixture.get("target_structure"), fixture.get("preconditions")
            strategy = fixture.get("strategy")
            if not isinstance(source, str) or not isinstance(target, str) or not isinstance(preconditions, dict) or not isinstance(strategy, str):
                return _reject(case_id, variant, "transfer-fixture-incomplete")
            compatible = preconditions.get("operation_preserved") is True and preconditions.get("complexity_preserved") is True and preconditions.get("representation_adapter") is True
            if source != target and not compatible:
                return {"case_id": case_id, "variant": variant, "rejected": False, "transfer": "ABSTAIN", "reason": "structural-preconditions-unvalidated"}
            return {"case_id": case_id, "variant": variant, "rejected": False, "transfer": "VALIDATED", "strategy": strategy, "source_structure": source, "target_structure": target}
        if case_id == "MGL5-INF-0660":
            strategies = fixture.get("strategies")
            if not isinstance(strategies, list) or len(strategies) != 2 or any(not isinstance(s, dict) or not isinstance(s.get("name"), str) or not isinstance(s.get("mean"), (int, float)) or not math.isfinite(s["mean"]) or not isinstance(s.get("interval"), list) or len(s["interval"]) != 2 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in s["interval"]) or s["interval"][0] > s["interval"][1] for s in strategies):
                return _reject(case_id, variant, "invalid-uncertainty-fixture")
            a, b = strategies
            overlap = max(a["interval"][0], b["interval"][0]) <= min(a["interval"][1], b["interval"][1])
            decision = "EXPERIMENT_REQUIRED" if overlap else ("SELECT_A" if a["mean"] < b["mean"] else "SELECT_B")
            return {"case_id": case_id, "variant": variant, "rejected": False, "decision": decision, "intervals_overlap": overlap, "additional_experiment": overlap}
    except (TypeError, ValueError, KeyError, ZeroDivisionError, OverflowError):
        return _reject(case_id, variant, "fixture-type-or-value-error")
    return _reject(case_id, variant, "unsupported-case")


def _wrap(expected_case_id: str):
    def executor(case_id: str, variant: str, fixture: dict) -> dict:
        if case_id != expected_case_id:
            raise ValueError(f"case identity mismatch: expected {expected_case_id}")
        return run(expected_case_id, variant, fixture)
    executor.__name__ = f"d14_{expected_case_id[-4:]}"
    return executor


EXECUTORS = {f"d14_{n:04d}": _wrap(f"MGL5-INF-{n:04d}") for n in range(651, 661)}
