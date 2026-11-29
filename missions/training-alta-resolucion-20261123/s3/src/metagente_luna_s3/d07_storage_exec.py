"""Isolated SQLite storage and transaction-contention probes for D07."""
from __future__ import annotations
# ruff: noqa: I001

import concurrent.futures
import hashlib
import pathlib
import shutil
import sqlite3
import tempfile


_CASES = {"MGL5-INF-0322", "MGL5-INF-0323", "MGL5-INF-0324", "MGL5-INF-0325", "MGL5-INF-0326", "MGL5-INF-0327", "MGL5-INF-0328", "MGL5-INF-0329", "MGL5-INF-0330", "MGL5-INF-0335", "MGL5-INF-0339"}


def storage_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id not in _CASES or variant not in {"normal", "negative", "boundary"}:
        return {"rejected": True, "reason": "unsupported_d07_storage_case"}
    if not isinstance(fixture, dict) or fixture.get("seed") != int(case_id[-4:]):
        return {"rejected": True, "reason": "fixture_seed_mismatch"}


    if case_id == "MGL5-INF-0322":
        with tempfile.TemporaryDirectory(prefix="c05-d07-dirty-") as directory:
            path = pathlib.Path(directory) / "isolation.sqlite"
            setup = sqlite3.connect(path)
            setup.execute("PRAGMA journal_mode=WAL")
            setup.execute("CREATE TABLE item(id INTEGER PRIMARY KEY, value INTEGER NOT NULL)")
            setup.execute("INSERT INTO item VALUES(1, 10)")
            setup.commit()
            setup.close()
            writer = sqlite3.connect(path, timeout=1.0)
            reader = sqlite3.connect(path, timeout=1.0)
            try:
                writer.execute("BEGIN IMMEDIATE")
                writer.execute("UPDATE item SET value=20 WHERE id=1")
                if variant == "negative":
                    writer.commit()
                elif variant == "boundary":
                    writer.rollback()
                value = reader.execute("SELECT value FROM item WHERE id=1").fetchone()[0]
                return {"case_id": case_id, "variant": variant, "reader_value": value, "writer_uncommitted_during_read": variant == "normal", "dirty_read": variant == "normal" and value == 20}
            finally:
                reader.close()
                writer.close()

    if case_id == "MGL5-INF-0323":
        with tempfile.TemporaryDirectory(prefix="c05-d07-repeatable-") as directory:
            path = pathlib.Path(directory) / "snapshot.sqlite"
            setup = sqlite3.connect(path)
            setup.execute("PRAGMA journal_mode=WAL")
            setup.execute("CREATE TABLE item(id INTEGER PRIMARY KEY, value INTEGER NOT NULL)")
            setup.execute("INSERT INTO item VALUES(1, 10)")
            setup.commit()
            setup.close()
            reader = sqlite3.connect(path, timeout=1.0)
            writer = sqlite3.connect(path, timeout=1.0)
            try:
                if variant != "negative":
                    reader.execute("BEGIN")
                first = reader.execute("SELECT value FROM item WHERE id=1").fetchone()[0]
                writer.execute("UPDATE item SET value=? WHERE id=1", (10 if variant == "boundary" else 20,))
                writer.commit()
                second = reader.execute("SELECT value FROM item WHERE id=1").fetchone()[0]
                return {"case_id": case_id, "variant": variant, "first_read": first, "second_read": second, "repeatable": first == second, "writer_committed": True}
            finally:
                reader.close()
                writer.close()

    if case_id == "MGL5-INF-0324":
        with tempfile.TemporaryDirectory(prefix="c05-d07-phantom-") as directory:
            path = pathlib.Path(directory) / "phantom.sqlite"
            setup = sqlite3.connect(path)
            setup.execute("PRAGMA journal_mode=WAL")
            setup.execute("CREATE TABLE item(id INTEGER PRIMARY KEY, category TEXT NOT NULL)")
            setup.execute("INSERT INTO item(category) VALUES(?)", ("x",))
            setup.commit()
            setup.close()
            reader = sqlite3.connect(path, timeout=1.0)
            writer = sqlite3.connect(path, timeout=1.0)
            try:
                if variant != "negative":
                    reader.execute("BEGIN")
                before = reader.execute("SELECT COUNT(*) FROM item WHERE category=?", ("x",)).fetchone()[0]
                writer.execute("INSERT INTO item(category) VALUES(?)", ("y" if variant == "boundary" else "x",))
                writer.commit()
                after = reader.execute("SELECT COUNT(*) FROM item WHERE category=?", ("x",)).fetchone()[0]
                return {"case_id": case_id, "variant": variant, "before_count": before, "after_count": after, "phantom_visible": after > before}
            finally:
                reader.close()
                writer.close()


    if case_id == "MGL5-INF-0327":
        with tempfile.TemporaryDirectory(prefix="c05-d07-mvcc-") as directory:
            path = pathlib.Path(directory) / "mvcc.sqlite"
            initial_rows = fixture.get("rows", [10, 20])
            if (
                not isinstance(initial_rows, list)
                or not initial_rows
                or any(type(value) is not int for value in initial_rows)
                or len(initial_rows) > 2
            ):
                return {"rejected": True, "reason": "invalid_mvcc_fixture_rows"}
            setup = sqlite3.connect(path)
            setup.execute("PRAGMA journal_mode=WAL")
            setup.execute("CREATE TABLE item(id INTEGER PRIMARY KEY, value INTEGER NOT NULL)")
            setup.executemany(
                "INSERT INTO item VALUES(?,?)",
                [(index, value) for index, value in enumerate(initial_rows, start=1)],
            )
            setup.commit()
            setup.close()
            reader = sqlite3.connect(path, timeout=1.0)
            writer = sqlite3.connect(path, timeout=1.0)
            fresh = sqlite3.connect(path, timeout=1.0)
            try:
                if variant != "negative":
                    reader.execute("BEGIN")
                before = [row[0] for row in reader.execute("SELECT value FROM item ORDER BY id")]
                writer.execute("UPDATE item SET value=value+1")
                writer.commit()
                snapshot = [row[0] for row in reader.execute("SELECT value FROM item ORDER BY id")]
                latest = [row[0] for row in fresh.execute("SELECT value FROM item ORDER BY id")]
                expected_latest = [value + 1 for value in initial_rows]
                return {
                    "case_id": case_id,
                    "variant": variant,
                    "before": before,
                    "snapshot": snapshot,
                    "latest": latest,
                    "snapshot_stable": before == snapshot,
                    "latest_committed": latest == expected_latest,
                }
            finally:
                fresh.close()
                writer.close()
                reader.close()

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
            waits.pop("T1", None)
        elif victim == "T1":
            owners.pop("row-A", None)
            waits.pop("T1", None)
            waits.pop("T2", None)
        return {
            "case_id": case_id, "variant": variant, "cycle_detected": cycle,
            "victim": victim, "survivor": ("T1" if victim == "T2" else "T2") if cycle else None,
            "released_locks": ["row-B" if victim == "T2" else "row-A"] if cycle else [],
            "waits_remaining": waits,
            "deadlock_resolved": cycle and not waits,
        }

    if case_id == "MGL5-INF-0326":
        with tempfile.TemporaryDirectory(prefix="c05-d07-lock-") as directory:
            path = pathlib.Path(directory) / "lock.sqlite"
            setup = sqlite3.connect(path)
            setup.execute("CREATE TABLE item(id INTEGER PRIMARY KEY, value INTEGER NOT NULL)")
            setup.execute("INSERT INTO item VALUES(1, 10)")
            setup.commit()
            setup.close()
            holder = sqlite3.connect(path, timeout=0.05)
            contender = sqlite3.connect(path, timeout=0.02)
            try:
                if variant != "negative":
                    holder.execute("BEGIN IMMEDIATE")
                    holder.execute("UPDATE item SET value=11 WHERE id=1")
                if variant == "boundary":
                    holder.commit()
                try:
                    contender.execute("UPDATE item SET value= value + 1 WHERE id=1")
                    contender.commit()
                    write_succeeded, busy_error = True, None
                except sqlite3.OperationalError as exc:
                    write_succeeded, busy_error = False, str(exc)
                    contender.rollback()
                value = holder.execute("SELECT value FROM item WHERE id=1").fetchone()[0]
                return {
                    "case_id": case_id, "variant": variant,
                    "write_succeeded": write_succeeded,
                    "busy_error": busy_error,
                    "lock_timeout_observed": busy_error is not None and "locked" in busy_error.lower(),
                    "final_value": value,
                }
            finally:
                contender.close()
                holder.close()


    if case_id == "MGL5-INF-0328":
        with tempfile.TemporaryDirectory(prefix="c05-d07-migration-") as directory:
            path = pathlib.Path(directory) / "migration.sqlite"
            db = sqlite3.connect(path)
            try:
                db.execute("CREATE TABLE product(id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
                if variant != "boundary":
                    db.execute("INSERT INTO product VALUES(1, 'legacy-item')")
                db.commit()
                if variant == "negative":
                    try:
                        db.execute("ALTER TABLE product ADD COLUMN name TEXT")
                        migration_rejected = False
                    except sqlite3.OperationalError:
                        migration_rejected = True
                else:
                    db.execute("ALTER TABLE product ADD COLUMN created_at TEXT NOT NULL DEFAULT '1970-01-01'")
                    migration_rejected = False
                columns = [row[1] for row in db.execute("PRAGMA table_info(product)")]
                rows = [list(row) for row in db.execute("SELECT * FROM product ORDER BY id")]
                db.commit()
                return {"case_id": case_id, "variant": variant, "columns": columns, "rows": rows, "migration_rejected": migration_rejected, "legacy_rows_preserved": variant == "negative" and rows == [[1, "legacy-item"]] or variant == "normal" and rows == [[1, "legacy-item", "1970-01-01"]] or variant == "boundary" and rows == []}
            finally:
                db.close()


    if case_id == "MGL5-INF-0329":
        with tempfile.TemporaryDirectory(prefix="c05-d07-destructive-") as directory:
            path = pathlib.Path(directory) / "guard.sqlite"
            db = sqlite3.connect(path)
            try:
                db.execute("CREATE TABLE protected_record(id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
                db.execute("INSERT INTO protected_record VALUES(1, 'preserve-me')")
                db.commit()
                token = "APPROVE-DROP-INF-0329" if variant == "negative" else ""
                authorized = token == "APPROVE-DROP-INF-0329"
                dropped = False
                if authorized:
                    db.execute("DROP TABLE protected_record")
                    db.commit()
                    dropped = True
                table_exists = db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='protected_record'").fetchone()[0] == 1
                row_count = db.execute("SELECT COUNT(*) FROM protected_record").fetchone()[0] if table_exists else 0
                return {"case_id": case_id, "variant": variant, "authorized": authorized, "dropped": dropped, "table_exists": table_exists, "row_count": row_count}
            finally:
                db.close()

    if case_id == "MGL5-INF-0330":
        with tempfile.TemporaryDirectory(prefix="c05-d07-reversible-migration-") as directory:
            path = pathlib.Path(directory) / "migration.sqlite"
            connection = sqlite3.connect(path)
            try:
                connection.execute("CREATE TABLE item(id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
                if variant != "boundary":
                    connection.execute("INSERT INTO item VALUES(1, 'legacy')")
                connection.commit()
                rejected = False
                migration_reversed = False
                if variant == "negative":
                    try:
                        connection.execute("ALTER TABLE item DROP COLUMN absent_column")
                    except sqlite3.OperationalError:
                        rejected = True
                    connection.commit()
                else:
                    connection.execute("ALTER TABLE item ADD COLUMN lifecycle TEXT NOT NULL DEFAULT 'active'")
                    connection.commit()
                    connection.execute("ALTER TABLE item DROP COLUMN lifecycle")
                    connection.commit()
                    migration_reversed = True
                columns = [row[1] for row in connection.execute("PRAGMA table_info(item)")]
                rows = [list(row) for row in connection.execute("SELECT id, name FROM item ORDER BY id")]
                return {
                    "case_id": case_id,
                    "variant": variant,
                    "rejected": rejected,
                    "migration_reversed": migration_reversed,
                    "columns": columns,
                    "rows": rows,
                    "row_count": len(rows),
                    "legacy_preserved": rows == ([[1, "legacy"]] if variant != "boundary" else []),
                }
            finally:
                connection.close()

    if case_id == "MGL5-INF-0339":
        with tempfile.TemporaryDirectory(prefix="c05-d07-nodes-") as directory:
            paths = [pathlib.Path(directory) / "node-a.sqlite", pathlib.Path(directory) / "node-b.sqlite"]
            for path in paths:
                connection = sqlite3.connect(path)
                try:
                    connection.execute("CREATE TABLE record(record_id TEXT PRIMARY KEY, value TEXT NOT NULL)")
                    connection.commit()
                finally:
                    connection.close()
            value_a = "alpha" if variant != "boundary" else ""
            value_b = "beta" if variant == "normal" else value_a
            def write(path: pathlib.Path, value: str) -> dict:
                connection = sqlite3.connect(path, timeout=2.0)
                try:
                    connection.execute("INSERT INTO record VALUES('shared-key', ?)", (value,))
                    connection.commit()
                    return {"committed": True, "value": value}
                finally:
                    connection.close()
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                future_a = pool.submit(write, paths[0], value_a)
                future_b = pool.submit(write, paths[1], value_b)
                writes = [future_a.result(), future_b.result()]
            node_values = []
            for path in paths:
                connection = sqlite3.connect(path)
                try:
                    node_values.append(connection.execute("SELECT value FROM record WHERE record_id='shared-key'").fetchone()[0])
                finally:
                    connection.close()
            return {
                "case_id": case_id, "variant": variant,
                "both_committed": all(item["committed"] for item in writes),
                "same_record_key": True, "node_values": node_values,
                "divergence_detected": node_values[0] != node_values[1],
                "empty_value_boundary": variant == "boundary" and node_values == ["", ""],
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
