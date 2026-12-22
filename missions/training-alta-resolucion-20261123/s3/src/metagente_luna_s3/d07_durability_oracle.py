"""Independent durability oracle. Does not import the executor."""
from __future__ import annotations

import hashlib


def _identity(arguments: dict, observed: dict) -> bool:
    return (
        isinstance(observed, dict)
        and observed.get("case_id") == arguments.get("case_id")
        and observed.get("variant") == arguments.get("variant")
        and observed.get("network_used") is False
        and observed.get("sleep_used") is False
    )


def _int(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _checksum(version: int, pages: list[str]) -> str:
    payload = f"{version}|{len(pages)}|" + "|".join(pages)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def durability_probe_oracle(arguments: dict, observed: dict) -> dict:
    case_id = arguments.get("case_id")
    fixture = arguments.get("fixture") if isinstance(arguments.get("fixture"), dict) else {}
    method = "independent replay of migration, backup, recovery, replication, and lag"
    if not _identity(arguments, observed):
        return {"ok": False, "method": method}
    ok = False
    if case_id == "MGL5-INF-0331":
        batches = fixture.get("batches")
        interrupt_after = _int(fixture.get("interrupt_after"))
        policy = fixture.get("policy")
        parsed: list[list[str]] | None = []
        if not isinstance(batches, list) or not batches:
            parsed = None
        else:
            for batch in batches:
                if not isinstance(batch, list) or not batch or any(not isinstance(item, str) or not item for item in batch):
                    parsed = None
                    break
                parsed.append(list(batch))
        if parsed is None or interrupt_after is None or interrupt_after < 0 or interrupt_after >= len(parsed) or policy not in {"resume", "revert"}:
            ok = observed.get("rejected") is True and observed.get("final_rows") == [] and observed.get("ambiguous") is True
        else:
            flat = [item for batch in parsed for item in batch]
            if len(flat) != len(set(flat)):
                ok = (
                    observed.get("rejected") is True
                    and observed.get("reason") == "ambiguous_state"
                    and observed.get("ambiguous") is True
                    and observed.get("final_rows") == []
                )
            else:
                expected = flat if policy == "resume" else []
                ok = (
                    observed.get("rejected") is False
                    and observed.get("ambiguous") is False
                    and observed.get("final_rows") == expected
                    and observed.get("resumed") is (policy == "resume")
                    and observed.get("reverted") is (policy == "revert")
                    and observed.get("discarded_partial") is True
                )
    elif case_id == "MGL5-INF-0332":
        schema = fixture.get("schema")
        rows = fixture.get("rows")
        schema_ok = (
            isinstance(schema, list)
            and bool(schema)
            and all(isinstance(column, str) and column for column in schema)
            and len(schema) == len(set(schema))
        )
        rows_ok = isinstance(rows, list) and all(isinstance(item, dict) and list(item) == schema for item in rows)
        if not schema_ok:
            ok = observed.get("rejected") is True and observed.get("reason") == "missing_schema" and observed.get("inventory_equal") is False
        elif not rows_ok:
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_rows" and observed.get("inventory_equal") is False
        else:
            ok = (
                observed.get("rejected") is False
                and observed.get("inventory_equal") is True
                and observed.get("row_count") == len(rows)
                and observed.get("schema") == list(schema)
            )
    elif case_id == "MGL5-INF-0333":
        version = _int(fixture.get("version"))
        pages = fixture.get("pages")
        page_ok = isinstance(pages, list) and all(isinstance(page, str) and page and all(char in "0123456789abcdef" for char in page) for page in pages)
        if version is None or not page_ok:
            ok = observed.get("rejected") is True and observed.get("integrity_ok") is False and observed.get("version_admitted") is False
        elif version != 1:
            ok = observed.get("rejected") is True and observed.get("reason") == "version_rejected" and observed.get("version_admitted") is False
        else:
            digest = _checksum(version, list(pages))
            supplied = fixture.get("checksum")
            if supplied is not None and supplied != digest:
                ok = (
                    observed.get("rejected") is True
                    and observed.get("reason") == "checksum_mismatch"
                    and observed.get("integrity_ok") is False
                    and observed.get("version_admitted") is True
                    and observed.get("page_count") == len(pages)
                )
            else:
                ok = (
                    observed.get("rejected") is False
                    and observed.get("integrity_ok") is True
                    and observed.get("version_admitted") is True
                    and observed.get("page_count") == len(pages)
                    and observed.get("checksum") == digest
                )
    elif case_id == "MGL5-INF-0334":
        events = fixture.get("events")
        restore_before = _int(fixture.get("restore_before"))
        parsed: list[dict] | str | None = []
        last: int | None = None
        if not isinstance(events, list) or not events:
            parsed = None
        else:
            for item in events:
                stamp = _int(item.get("t")) if isinstance(item, dict) else None
                copied = item.get("row") if isinstance(item, dict) else None
                if stamp is None or not isinstance(copied, str) or not copied:
                    parsed = None
                    break
                if last is not None and stamp <= last:
                    parsed = "unordered"
                    break
                last = stamp
                parsed.append({"t": stamp, "row": copied})
        if parsed == "unordered":
            ok = observed.get("rejected") is True and observed.get("reason") == "unordered_log" and observed.get("restored") == []
        elif parsed is None or restore_before is None:
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_log" and observed.get("restored") == []
        elif restore_before > parsed[-1]["t"]:
            ok = observed.get("rejected") is True and observed.get("reason") == "late_row_included" and observed.get("restored") == []
        else:
            restored = [item["row"] for item in parsed if item["t"] < restore_before]
            excluded = [item["row"] for item in parsed if item["t"] >= restore_before]
            ok = observed.get("rejected") is False and observed.get("restored") == restored and observed.get("excluded") == excluded
    elif case_id == "MGL5-INF-0336":
        records = fixture.get("records")
        parsed: list[dict] | str | None = []
        last: int | None = None
        if not isinstance(records, list) or not records:
            parsed = None
        else:
            for item in records:
                if not isinstance(item, dict):
                    parsed = None
                    break
                lsn = _int(item.get("lsn"))
                operation = item.get("op")
                if lsn is None or operation not in {"insert", "commit"}:
                    parsed = None
                    break
                if last is not None and lsn <= last:
                    parsed = "unordered"
                    break
                last = lsn
                if operation == "insert" and (not isinstance(item.get("row"), str) or not item.get("row")):
                    parsed = None
                    break
                parsed.append(item)
        if parsed == "unordered":
            ok = observed.get("rejected") is True and observed.get("reason") == "order_violation" and observed.get("ordered") is False and observed.get("redo_rows") == []
        elif parsed is None:
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_log"
        else:
            commits = [item["lsn"] for item in parsed if item["op"] == "commit"]
            if not commits:
                ok = observed.get("rejected") is True and observed.get("reason") == "no_recovery_point" and observed.get("ordered") is True
            else:
                recovery = commits[-1]
                redo = [item["row"] for item in parsed if item["op"] == "insert" and item["lsn"] <= recovery]
                ok = (
                    observed.get("rejected") is False
                    and observed.get("ordered") is True
                    and observed.get("recovery_lsn") == recovery
                    and observed.get("redo_rows") == redo
                )
    elif case_id == "MGL5-INF-0337":
        copied = fixture.get("row")
        max_lag = _int(fixture.get("max_lag"))
        replica_lag = _int(fixture.get("replica_lag"))
        present = fixture.get("replica_has_row")
        if not isinstance(copied, str) or not copied or max_lag is None or max_lag < 0 or replica_lag is None or replica_lag < 0 or not isinstance(present, bool):
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_replica" and observed.get("converged") is False
        elif present is not True:
            ok = (
                observed.get("rejected") is True
                and observed.get("reason") == "replica_missing"
                and observed.get("converged") is False
                and observed.get("replica_lag") == replica_lag
                and observed.get("max_lag") == max_lag
            )
        elif replica_lag > max_lag:
            ok = observed.get("rejected") is True and observed.get("reason") == "lag_exceeded" and observed.get("converged") is False
        else:
            ok = (
                observed.get("rejected") is False
                and observed.get("converged") is True
                and observed.get("replica_lag") == replica_lag
                and observed.get("max_lag") == max_lag
            )
    elif case_id == "MGL5-INF-0338":
        delay = _int(fixture.get("delay_s"))
        reported = _int(fixture.get("reported_lag_s"))
        claims = fixture.get("claims_immediate")
        if delay != 5 or reported is None or not isinstance(claims, bool):
            ok = observed.get("rejected") is True and observed.get("reason") == "invalid_delay" and observed.get("metric_matches") is False
        elif claims or reported != delay:
            ok = (
                observed.get("rejected") is True
                and observed.get("reason") == "false_immediate_consistency"
                and observed.get("immediate_consistency") is False
                and observed.get("metric_matches") is False
            )
        else:
            read_at = _int(fixture.get("read_at_s")) if "read_at_s" in fixture else None
            visible = read_at is not None and read_at >= delay
            ok = (
                observed.get("rejected") is False
                and observed.get("lag_s") == 5
                and observed.get("immediate_consistency") is False
                and observed.get("metric_matches") is True
                and observed.get("visible_after_delay") is visible
            )
    return {"ok": bool(ok), "method": method}
