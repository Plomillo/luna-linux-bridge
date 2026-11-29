"""Independent D07 storage and deadlock invariant checks."""
from __future__ import annotations


def storage_oracle(arguments: dict, observed: dict) -> dict:
    case_id, variant = arguments.get("case_id"), arguments.get("variant")
    if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != variant:
        return {"ok": False, "method": "independent storage invariant adjudication"}
    if case_id == "MGL5-INF-0325":
        expected_cycle = variant != "negative"
        expected_victim = "T2" if variant == "normal" else "T1" if variant == "boundary" else None
        expected_survivor = "T1" if expected_victim == "T2" else "T2" if expected_victim == "T1" else None
        checks = [
            observed.get("cycle_detected") is expected_cycle,
            observed.get("victim") == expected_victim,
            observed.get("survivor") == expected_survivor,
            observed.get("deadlock_resolved") is expected_cycle,
            observed.get("waits_remaining") == ({} if expected_cycle else {"T1": "T2"}),
        ]
    elif case_id == "MGL5-INF-0326":
        if variant == "normal":
            checks = [observed.get("write_succeeded") is False, observed.get("lock_timeout_observed") is True, observed.get("final_value") == 11]
        elif variant == "negative":
            checks = [observed.get("write_succeeded") is True, observed.get("lock_timeout_observed") is False, observed.get("final_value") == 11]
        else:
            checks = [observed.get("write_succeeded") is True, observed.get("lock_timeout_observed") is False, observed.get("final_value") == 12]
    elif case_id == "MGL5-INF-0339":
        expected_divergence = variant == "normal"
        expected_values = (
            ["alpha", "beta"] if expected_divergence
            else ["", ""] if variant == "boundary"
            else ["alpha", "alpha"]
        )
        checks = [
            observed.get("both_committed") is True,
            observed.get("same_record_key") is True,
            observed.get("node_values") == expected_values,
            observed.get("divergence_detected") is expected_divergence,
            observed.get("empty_value_boundary") is (variant == "boundary"),
        ]
    elif case_id == "MGL5-INF-0335":
        expected_corrupt = variant != "negative"
        checks = [
            observed.get("copy_only") is True,
            observed.get("source_unchanged") is True,
            observed.get("corruption_applied") is expected_corrupt,
            observed.get("integrity_failed") is expected_corrupt,
            bool(observed.get("messages")),
            observed.get("source_hash_stable") is True,
            observed.get("corruption_offset") == (
                None if variant == "negative" else 100 if variant == "boundary" else 4096
            ),
        ]
    else:
        return {"ok": False, "method": "independent storage invariant adjudication", "reason": "unknown_case"}
    return {"ok": all(checks), "checks": checks, "method": "independent storage/transaction invariants"}
