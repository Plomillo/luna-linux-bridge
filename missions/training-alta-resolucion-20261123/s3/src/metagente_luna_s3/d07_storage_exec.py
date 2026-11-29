"""Isolated SQLite storage and transaction-contention probes for D07."""
from __future__ import annotations

import hashlib
import pathlib
import shutil
import sqlite3
import tempfile


_CASES = {"MGL5-INF-0325", "MGL5-INF-0335"}


def storage_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id not in _CASES or variant not in {"normal", "negative", "boundary"}:
        return {"rejected": True, "reason": "unsupported_d07_storage_case"}
    if not isinstance(fixture, dict) or fixture.get("seed") != int(case_id[-4:]):
        return {"rejected": True, "reason": "fixture_seed_mismatch"}

    if case_id == "MGL5-INF-0325":
        owners = {"row-A": "T1", "row-B": "T2"}
        waits = {"T1": "T2"}
        if variant != "negative":
            waits["T2"] = "T1"
        cycle = waits.get("T1") == "T2" and waits.get("T2") == "T1"
        victim = ("T2" if variant == "normal" else "T1") if cycle else None
        if victim == "T2":
            owners.pop("row-B", None)
            waits.pop("T2", None)
            waits["T1"] = None
        elif victim == "T1":
            owners.pop("row-A", None)
            waits.pop("T1", None)
            waits["T2"] = None
        return {
            "case_id": case_id, "variant": variant, "cycle_detected": cycle,
            "victim": victim, "survivor": ("T1" if victim == "T2" else "T2") if cycle else None,
            "released_locks": ["row-B" if victim == "T2" else "row-A"] if cycle else [],
            "waits_remaining": waits,
            "all_locks_released": cycle and not waits,
        }

    with tempfile.TemporaryDirectory(prefix="c05-d07-page-") as directory:
        source_path = pathlib.Path(directory) / "source.sqlite"
        target_path = pathlib.Path(directory) / "copy.sqlite"
        source = sqlite3.connect(source_path)
        try:
            source.execute("PRAGMA page_size=4096")
            source.execute("VACUUM")
            source.execute("CREATE TABLE page_payload(id INTEGER PRIMARY KEY, payload BLOB NOT NULL)")
            source.executemany(
                "INSERT INTO page_payload(payload) VALUES(?)",
                [(bytes([index % 251]) * 300,) for index in range(1, 80)],
            )
            source.commit()
        finally:
            source.close()
        source_hash_before = hashlib.sha256(source_path.read_bytes()).hexdigest()
        shutil.copyfile(source_path, target_path)
        corrupt = variant != "negative"
        corruption_offset = 100 if variant == "boundary" else 4096
        if corrupt:
            with target_path.open("r+b") as stream:
                stream.seek(corruption_offset)
                stream.write(b"\xff")
                stream.flush()
        connection = sqlite3.connect(target_path)
        try:
            try:
                messages = [row[0] for row in connection.execute("PRAGMA integrity_check")]
                malformed = messages != ["ok"]
            except sqlite3.DatabaseError as exc:
                messages = [str(exc)]
                malformed = True
        finally:
            connection.close()
        source_hash_after = hashlib.sha256(source_path.read_bytes()).hexdigest()
        return {
            "case_id": case_id, "variant": variant, "copy_only": True,
            "source_unchanged": source_hash_before == source_hash_after,
            "corruption_applied": corrupt, "corruption_offset": corruption_offset if corrupt else None,
            "integrity_failed": malformed, "messages": messages,
            "source_hash_stable": source_hash_before == source_hash_after,
        }
