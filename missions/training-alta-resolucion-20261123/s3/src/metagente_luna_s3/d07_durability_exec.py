"""Source-bound durability probes for INF-0331..0334 and INF-0336..0338.

No sockets and no sleeps. Replica lag is a recorded metric, not a wall-clock wait.
"""
from __future__ import annotations

import hashlib

_CASES = {
    "MGL5-INF-0331",
    "MGL5-INF-0332",
    "MGL5-INF-0333",
    "MGL5-INF-0334",
    "MGL5-INF-0336",
    "MGL5-INF-0337",
    "MGL5-INF-0338",
}
_ADMITTED_VERSION = 1


def _base(case_id: str, variant: str, rejected: bool, reason: str | None) -> dict:
    return {
        "case_id": case_id,
        "variant": variant,
        "rejected": rejected,
        "reason": reason,
        "network_used": False,
        "sleep_used": False,
    }


def _seed_ok(case_id: str, fixture: dict) -> bool:
    if not isinstance(fixture, dict):
        return False
    seed = fixture.get("seed")
    suffix = case_id.rsplit("-", 1)[-1]
    if not suffix.isdecimal():
        return False
    return isinstance(seed, int) and not isinstance(seed, bool) and seed == int(suffix)


def _int(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _batches(value: object) -> list[list[str]] | None:
    if not isinstance(value, list) or not value:
        return None
    parsed: list[list[str]] = []
    for batch in value:
        if not isinstance(batch, list) or not batch:
            return None
        rows: list[str] = []
        for row in batch:
            if not isinstance(row, str) or not row:
                return None
            rows.append(row)
        parsed.append(rows)
    return parsed


def _checksum(version: int, pages: list[str]) -> str:
    payload = f"{version}|{len(pages)}|" + "|".join(pages)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _pages(value: object) -> list[str] | None:
    if not isinstance(value, list):
        return None
    pages: list[str] = []
    for page in value:
        if not isinstance(page, str) or not page or any(char not in "0123456789abcdef" for char in page):
            return None
        pages.append(page)
    return pages


def _events(value: object) -> list[dict] | str | None:
    if not isinstance(value, list) or not value:
        return None
    rows: list[dict] = []
    last: int | None = None
    for item in value:
        if not isinstance(item, dict):
            return None
        stamp = _int(item.get("t"))
        row = item.get("row")
        if stamp is None or not isinstance(row, str) or not row:
            return None
        if last is not None and stamp <= last:
            return "unordered"
        last = stamp
        rows.append({"t": stamp, "row": row})
    return rows


def _records(value: object) -> list[dict] | str | None:
    if not isinstance(value, list) or not value:
        return None
    rows: list[dict] = []
    last: int | None = None
    for item in value:
        if not isinstance(item, dict):
            return None
        lsn = _int(item.get("lsn"))
        operation = item.get("op")
        if lsn is None or operation not in {"insert", "commit"}:
            return None
        if last is not None and lsn <= last:
            return "unordered"
        last = lsn
        if operation == "insert":
            row = item.get("row")
            if not isinstance(row, str) or not row:
                return None
            rows.append({"lsn": lsn, "op": operation, "row": row})
        else:
            rows.append({"lsn": lsn, "op": operation})
    return rows


def durability_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id not in _CASES or variant not in {"normal", "negative", "boundary"} or not _seed_ok(case_id, fixture):
        return _base(case_id, variant, True, "invalid_fixture")
    if case_id == "MGL5-INF-0331":
        batches = _batches(fixture.get("batches"))
        interrupt_after = _int(fixture.get("interrupt_after"))
        policy = fixture.get("policy")
        if batches is None:
            row = _base(case_id, variant, True, "invalid_batches")
            row.update({"final_rows": [], "ambiguous": True, "resumed": False, "reverted": False})
            return row
        if interrupt_after is None or interrupt_after < 0 or interrupt_after >= len(batches):
            row = _base(case_id, variant, True, "invalid_interrupt")
            row.update({"final_rows": [], "ambiguous": True, "resumed": False, "reverted": False})
            return row
        if policy not in {"resume", "revert"}:
            row = _base(case_id, variant, True, "missing_policy")
            row.update({"final_rows": [], "ambiguous": True, "resumed": False, "reverted": False})
            return row
        flat = [item for batch in batches for item in batch]
        if len(flat) != len(set(flat)):
            row = _base(case_id, variant, True, "ambiguous_state")
            row.update({"final_rows": [], "ambiguous": True, "resumed": False, "reverted": False})
            return row
        resumed = policy == "resume"
        row = _base(case_id, variant, False, None)
        row.update({
            "final_rows": flat if resumed else [],
            "ambiguous": False,
            "resumed": resumed,
            "reverted": not resumed,
            "discarded_partial": True,
        })
        return row
    if case_id == "MGL5-INF-0332":
        schema = fixture.get("schema")
        rows = fixture.get("rows")
        if (
            not isinstance(schema, list)
            or not schema
            or any(not isinstance(column, str) or not column for column in schema)
            or len(schema) != len(set(schema))
        ):
            row = _base(case_id, variant, True, "missing_schema")
            row.update({"inventory_equal": False, "row_count": 0})
            return row
        if not isinstance(rows, list) or any(not isinstance(item, dict) or list(item) != schema for item in rows):
            row = _base(case_id, variant, True, "invalid_rows")
            row.update({"inventory_equal": False, "row_count": 0})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"inventory_equal": True, "row_count": len(rows), "schema": list(schema)})
        return row
    if case_id == "MGL5-INF-0333":
        version = _int(fixture.get("version"))
        pages = _pages(fixture.get("pages"))
        if version is None or pages is None:
            row = _base(case_id, variant, True, "invalid_image")
            row.update({"integrity_ok": False, "version_admitted": False, "page_count": 0})
            return row
        if version != _ADMITTED_VERSION:
            row = _base(case_id, variant, True, "version_rejected")
            row.update({"integrity_ok": False, "version_admitted": False, "page_count": len(pages)})
            return row
        digest = _checksum(version, pages)
        supplied = fixture.get("checksum")
        if supplied is not None and supplied != digest:
            row = _base(case_id, variant, True, "checksum_mismatch")
            row.update({"integrity_ok": False, "version_admitted": True, "page_count": len(pages)})
            return row
        row = _base(case_id, variant, False, None)
        row.update({
            "integrity_ok": True,
            "version_admitted": True,
            "page_count": len(pages),
            "checksum": digest,
        })
        return row
    if case_id == "MGL5-INF-0334":
        events = _events(fixture.get("events"))
        restore_before = _int(fixture.get("restore_before"))
        if events == "unordered":
            row = _base(case_id, variant, True, "unordered_log")
            row.update({"restored": [], "excluded": []})
            return row
        if events is None or restore_before is None:
            row = _base(case_id, variant, True, "invalid_log")
            row.update({"restored": [], "excluded": []})
            return row
        if restore_before > events[-1]["t"]:
            row = _base(case_id, variant, True, "late_row_included")
            row.update({"restored": [], "excluded": []})
            return row
        restored = [item["row"] for item in events if item["t"] < restore_before]
        excluded = [item["row"] for item in events if item["t"] >= restore_before]
        row = _base(case_id, variant, False, None)
        row.update({"restored": restored, "excluded": excluded})
        return row
    if case_id == "MGL5-INF-0336":
        records = _records(fixture.get("records"))
        if records == "unordered":
            row = _base(case_id, variant, True, "order_violation")
            row.update({"ordered": False, "recovery_lsn": None, "redo_rows": []})
            return row
        if records is None:
            row = _base(case_id, variant, True, "invalid_log")
            row.update({"ordered": False, "recovery_lsn": None, "redo_rows": []})
            return row
        commits = [item["lsn"] for item in records if item["op"] == "commit"]
        if not commits:
            row = _base(case_id, variant, True, "no_recovery_point")
            row.update({"ordered": True, "recovery_lsn": None, "redo_rows": []})
            return row
        recovery_lsn = commits[-1]
        redo = [item["row"] for item in records if item["op"] == "insert" and item["lsn"] <= recovery_lsn]
        row = _base(case_id, variant, False, None)
        row.update({"ordered": True, "recovery_lsn": recovery_lsn, "redo_rows": redo})
        return row
    if case_id == "MGL5-INF-0337":
        copied = fixture.get("row")
        max_lag = _int(fixture.get("max_lag"))
        replica_lag = _int(fixture.get("replica_lag"))
        present = fixture.get("replica_has_row")
        if not isinstance(copied, str) or not copied or max_lag is None or max_lag < 0 or replica_lag is None or replica_lag < 0 or not isinstance(present, bool):
            row = _base(case_id, variant, True, "invalid_replica")
            row.update({"converged": False, "replica_lag": None, "max_lag": None})
            return row
        if present is not True:
            row = _base(case_id, variant, True, "replica_missing")
            row.update({"converged": False, "replica_lag": replica_lag, "max_lag": max_lag})
            return row
        if replica_lag > max_lag:
            row = _base(case_id, variant, True, "lag_exceeded")
            row.update({"converged": False, "replica_lag": replica_lag, "max_lag": max_lag})
            return row
        row = _base(case_id, variant, False, None)
        row.update({"converged": True, "replica_lag": replica_lag, "max_lag": max_lag})
        return row
    delay = _int(fixture.get("delay_s"))
    reported = _int(fixture.get("reported_lag_s"))
    claims = fixture.get("claims_immediate")
    if delay != 5 or reported is None or not isinstance(claims, bool):
        row = _base(case_id, variant, True, "invalid_delay")
        row.update({"lag_s": None, "immediate_consistency": False, "metric_matches": False, "visible_after_delay": False})
        return row
    read_at = _int(fixture.get("read_at_s")) if "read_at_s" in fixture else None
    visible = read_at is not None and read_at >= delay
    matches = reported == delay
    if claims or not matches:
        row = _base(case_id, variant, True, "false_immediate_consistency")
        row.update({
            "lag_s": reported,
            "immediate_consistency": False,
            "metric_matches": False,
            "visible_after_delay": False,
        })
        return row
    row = _base(case_id, variant, False, None)
    row.update({
        "lag_s": reported,
        "immediate_consistency": False,
        "metric_matches": True,
        "visible_after_delay": visible,
    })
    return row
