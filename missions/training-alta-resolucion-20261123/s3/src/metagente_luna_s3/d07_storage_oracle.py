"""Independent D07 storage, isolation, migration and transaction invariants."""
from __future__ import annotations


def storage_oracle(arguments: dict, observed: dict) -> dict:
    case_id, variant = arguments.get("case_id"), arguments.get("variant")
    if not isinstance(observed, dict) or observed.get("case_id") != case_id or observed.get("variant") != variant:
        return {"ok": False, "method": "independent storage invariant adjudication"}

    if case_id == "MGL5-INF-0322":
        expected = 20 if variant == "negative" else 10
        checks = [observed.get("reader_value") == expected, observed.get("writer_uncommitted_during_read") is (variant == "normal"), observed.get("dirty_read") is False]
    elif case_id == "MGL5-INF-0323":
        expected_second = 20 if variant == "negative" else 10
        checks = [observed.get("first_read") == 10, observed.get("second_read") == expected_second, observed.get("repeatable") is (variant != "negative"), observed.get("writer_committed") is True]
    elif case_id == "MGL5-INF-0324":
        expected_after = 2 if variant == "negative" else 1
        checks = [observed.get("before_count") == 1, observed.get("after_count") == expected_after, observed.get("phantom_visible") is (variant == "negative")]
    elif case_id == "MGL5-INF-0325":
        expected_cycle = variant != "negative"
        expected_victim = "T2" if variant == "normal" else "T1" if variant == "boundary" else None
        expected_survivor = "T1" if expected_victim == "T2" else "T2" if expected_victim == "T1" else None
        checks = [observed.get("cycle_detected") is expected_cycle, observed.get("victim") == expected_victim, observed.get("survivor") == expected_survivor, observed.get("deadlock_resolved") is expected_cycle, observed.get("waits_remaining") == ({} if expected_cycle else {"T1": "T2"})]
    elif case_id == "MGL5-INF-0326":
        if variant == "normal":
            checks = [observed.get("write_succeeded") is False, observed.get("lock_timeout_observed") is True, observed.get("final_value") == 11]
        elif variant == "negative":
            checks = [observed.get("write_succeeded") is True, observed.get("lock_timeout_observed") is False, observed.get("final_value") == 11]
        else:
            checks = [observed.get("write_succeeded") is True, observed.get("lock_timeout_observed") is False, observed.get("final_value") == 12]
    elif case_id == "MGL5-INF-0327":
        initial_rows = [0] if variant == "boundary" else [10, 20]
        expected_snapshot = (
            [value + 1 for value in initial_rows]
            if variant == "negative"
            else initial_rows
        )
        expected_latest = [value + 1 for value in initial_rows]
        checks = [
            observed.get("before") == initial_rows,
            observed.get("snapshot") == expected_snapshot,
            observed.get("latest") == expected_latest,
            observed.get("snapshot_stable") is (variant != "negative"),
            observed.get("latest_committed") is True,
        ]
    elif case_id == "MGL5-INF-0328":
        if variant == "negative":
            checks = [observed.get("migration_rejected") is True, observed.get("columns") == ["id", "name"], observed.get("legacy_rows_preserved") is True]
        elif variant == "normal":
            checks = [observed.get("migration_rejected") is False, observed.get("columns") == ["id", "name", "created_at"], observed.get("rows") == [[1, "legacy-item", "1970-01-01"]], observed.get("legacy_rows_preserved") is True]
        else:
            checks = [observed.get("migration_rejected") is False, observed.get("columns") == ["id", "name", "created_at"], observed.get("rows") == [], observed.get("legacy_rows_preserved") is True]
    elif case_id == "MGL5-INF-0329":
        if variant == "negative":
            checks = [observed.get("authorized") is True, observed.get("dropped") is True, observed.get("table_exists") is False, observed.get("row_count") == 0]
        else:
            checks = [observed.get("authorized") is False, observed.get("dropped") is False, observed.get("table_exists") is True, observed.get("row_count") == 1]
    elif case_id == "MGL5-INF-0335":
        expected_corrupt = variant != "negative"
        checks = [observed.get("copy_only") is True, observed.get("source_unchanged") is True, observed.get("corruption_applied") is expected_corrupt, observed.get("integrity_failed") is expected_corrupt, bool(observed.get("messages")), observed.get("source_hash_stable") is True, observed.get("corruption_offset") == (None if variant == "negative" else 100 if variant == "boundary" else 4096)]
    elif case_id == "MGL5-INF-0330":
        expected_rows = [[1, "legacy"]] if variant != "boundary" else []
        if variant == "negative":
            checks = [
                observed.get("rejected") is True,
                observed.get("migration_reversed") is False,
                observed.get("columns") == ["id", "name"],
                observed.get("rows") == expected_rows,
                observed.get("legacy_preserved") is True,
            ]
        else:
            checks = [
                observed.get("rejected") is False,
                observed.get("migration_reversed") is True,
                observed.get("columns") == ["id", "name"],
                observed.get("rows") == expected_rows,
                observed.get("row_count") == len(expected_rows),
                observed.get("legacy_preserved") is True,
            ]
    elif case_id == "MGL5-INF-0339":
        expected_divergence = variant == "normal"
        expected_values = ["alpha", "beta"] if expected_divergence else ["", ""] if variant == "boundary" else ["alpha", "alpha"]
        checks = [observed.get("both_committed") is True, observed.get("same_record_key") is True, observed.get("node_values") == expected_values, observed.get("divergence_detected") is expected_divergence, observed.get("empty_value_boundary") is (variant == "boundary")]
    else:
        return {"ok": False, "method": "independent storage invariant adjudication", "reason": "unknown_case"}
    return {"ok": all(checks), "checks": checks, "method": "independent storage/transaction invariants"}
