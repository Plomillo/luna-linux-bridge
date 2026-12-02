"""Independent D14 reference checks. This module does not import the executor."""
from __future__ import annotations

import itertools


def verify(case_id: str, arguments: dict, observed: dict) -> dict:
    fixture = arguments.get("fixture", {}) if isinstance(arguments, dict) else {}
    if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != arguments.get("variant"):
        return {"ok": False, "method": "independent-case-binding"}
    if observed.get("rejected") is True:
        return {"ok": False, "method": "independent-rejection-is-not-normal-pass"}
    try:
        if case_id == "MGL5-INF-0651":
            values, target = fixture["values"], fixture["target"]
            ordered = all(x <= y for x, y in itertools.pairwise(values))
            expected_method = "binary" if fixture["ordered"] and ordered else "linear"
            expected_index = values.index(target) if target in values else -1
            ok = observed.get("method") == expected_method and observed.get("index") == expected_index and observed.get("precondition") == ordered
        elif case_id == "MGL5-INF-0652":
            rows = fixture["measurements"]
            expected = [{"size": row["size"], "method": "binary" if row["binary_cost"] < row["linear_cost"] else "linear", "cost": min(row["binary_cost"], row["linear_cost"])} for row in rows]
            ok = observed.get("calibrated") is True and observed.get("threshold") is None and observed.get("decisions") == expected
        elif case_id == "MGL5-INF-0653":
            feasible = [row for row in fixture["strategies"] if row["memory"] <= fixture["memory_budget"]]
            best = min(feasible, key=lambda row: (row["time"], row["memory"], row["name"]))
            ok = observed.get("selected") == best["name"] and observed.get("memory") == best["memory"] and observed.get("feasible") == sorted(row["name"] for row in feasible)
        elif case_id == "MGL5-INF-0654":
            approx = fixture["approximate"]
            expected = "approximate" if approx["error"] <= fixture["max_error"] and approx["cost"] < fixture["exact"]["cost"] else "exact"
            ok = observed.get("method") == expected and observed.get("within_tolerance") == (approx["error"] <= fixture["max_error"])
        elif case_id == "MGL5-INF-0655":
            feasible = [m for m in fixture["methods"] if m["p99_ms"] <= fixture["deadline_ms"]]
            best = min(feasible, key=lambda m: (m["p99_ms"], m["p95_ms"], m["name"]))
            ok = observed.get("selected") == best["name"] and observed.get("p99_ms") == best["p99_ms"] and observed.get("deadline_ms") == fixture["deadline_ms"]
        elif case_id == "MGL5-INF-0656":
            normalized = [{"name": m["name"], "per_operation_mj": m["energy_mj"] / m["operations"], "uncertainty": m.get("uncertainty", 0)} for m in fixture["measurements"]]
            best = min([m for m in normalized if m["per_operation_mj"] <= fixture["energy_budget_mj"]], key=lambda m: (m["per_operation_mj"], m["name"]))
            ok = observed.get("normalized") == normalized and observed.get("selected") == best["name"] and observed.get("uncertainty_recorded") is True
        elif case_id == "MGL5-INF-0657":
            def err(rows, threshold):
                return sum(int(row["size"] >= threshold) != int(row["time"] <= row["target"]) for row in rows)
            threshold = min(fixture["candidate_thresholds"], key=lambda t: (err(fixture["train"], t), t))
            test_err = err(fixture["test"], threshold)
            baseline_err = err(fixture["test"], fixture["baseline_threshold"])
            ok = observed.get("threshold") == threshold and observed.get("train_error") == err(fixture["train"], threshold) and observed.get("test_error") == test_err and observed.get("baseline_test_error") == baseline_err and observed.get("test_used_for_fit") is False
        elif case_id == "MGL5-INF-0658":
            cache = observed.get("failure_cache", [])
            ok = observed.get("retry_allowed") is False and len(cache) == 1 and cache[0]["strategy"] == fixture["failed_strategy"] and cache[0]["counterexample"] == fixture["counterexample"] and observed.get("counterexample_preserved") is True
        elif case_id == "MGL5-INF-0659":
            compatible = all(fixture["preconditions"].get(k) is True for k in ("operation_preserved", "complexity_preserved", "representation_adapter"))
            expected = "VALIDATED" if fixture["source_structure"] == fixture["target_structure"] or compatible else "ABSTAIN"
            ok = observed.get("transfer") == expected and observed.get("strategy") == fixture["strategy"] if expected == "VALIDATED" else observed.get("transfer") == "ABSTAIN"
        elif case_id == "MGL5-INF-0660":
            a, b = fixture["strategies"]
            overlap = max(a["interval"][0], b["interval"][0]) <= min(a["interval"][1], b["interval"][1])
            expected = "EXPERIMENT_REQUIRED" if overlap else ("SELECT_A" if a["mean"] < b["mean"] else "SELECT_B")
            ok = observed.get("intervals_overlap") == overlap and observed.get("decision") == expected and observed.get("additional_experiment") == overlap
        else:
            ok = False
    except (KeyError, TypeError, ValueError, ZeroDivisionError, OverflowError):
        ok = False
    return {"ok": bool(ok), "method": f"independent-D14-reference-{case_id[-4:]}", "result": "PASS" if ok else "FAIL"}


def _wrap(case_id: str):
    def oracle(arguments: dict, observed: dict) -> dict:
        return verify(case_id, arguments, observed)
    oracle.__name__ = f"d14_oracle_{case_id[-4:]}"
    return oracle

ORACLES = {f"d14_oracle_{n:04d}": _wrap(f"MGL5-INF-{n:04d}") for n in range(651, 661)}
