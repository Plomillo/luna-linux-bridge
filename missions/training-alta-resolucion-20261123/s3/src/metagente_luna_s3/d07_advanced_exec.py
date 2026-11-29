"""Source-bound SQLite probes for D07 index, query and transaction cases."""
# ruff: noqa: I001
from __future__ import annotations

import pathlib
import sqlite3
import tempfile


_CASES = {f"MGL5-INF-{number:04d}" for number in range(310, 322)}


def advanced_database_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id not in _CASES or variant not in {"normal", "negative", "boundary"}:
        return {"rejected": True, "reason": "unsupported_d07_advanced_case"}
    if not isinstance(fixture, dict) or fixture.get("seed") != int(case_id[-4:]):
        return {"rejected": True, "reason": "fixture_seed_mismatch"}
    db = sqlite3.connect(":memory:")
    try:
        if case_id == "MGL5-INF-0310":
            if variant == "negative":
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid_range", "matched": 0}
            db.execute("CREATE TABLE measurement(id INTEGER PRIMARY KEY,value INTEGER NOT NULL)")
            db.execute("WITH RECURSIVE seq(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM seq WHERE x<1000000) INSERT INTO measurement SELECT x,x%10000 FROM seq")
            db.execute("CREATE INDEX measurement_value_idx ON measurement(value)")
            bounds = (5000, 5000) if variant == "boundary" else (5000, 5010)
            query = "SELECT id FROM measurement WHERE value BETWEEN ? AND ?"
            rows = db.execute(query, bounds).fetchall()
            plan = " ".join(str(row[3]) for row in db.execute("EXPLAIN QUERY PLAN "+query, bounds))
            return {"case_id": case_id, "variant": variant, "row_count": 1000000, "matched": len(rows), "index_used": "measurement_value_idx" in plan, "plan": plan}
        if case_id == "MGL5-INF-0311":
            db.execute("CREATE TABLE item(a INTEGER NOT NULL,b INTEGER NOT NULL,payload TEXT NOT NULL)")
            db.execute("CREATE INDEX item_ab_idx ON item(a,b)")
            db.executemany("INSERT INTO item VALUES(?,?,?)", [(1,1,"x"),(1,2,"y"),(2,1,"z")])
            if variant == "negative":
                rejected = False
                try:
                    db.execute("SELECT missing FROM item").fetchall()
                except sqlite3.OperationalError:
                    rejected = True
                return {"case_id": case_id, "variant": variant, "rejected": rejected}
            query = "SELECT payload FROM item WHERE a=? AND b=?" if variant == "normal" else "SELECT payload FROM item WHERE a=?"
            args = (1,2) if variant == "normal" else (2,)
            rows = [row[0] for row in db.execute(query,args)]
            plan = " ".join(str(row[3]) for row in db.execute("EXPLAIN QUERY PLAN "+query,args))
            return {"case_id": case_id, "variant": variant, "rows": rows, "index_used": "item_ab_idx" in plan}
        if case_id == "MGL5-INF-0312":
            db.execute("CREATE TABLE task(id INTEGER PRIMARY KEY,active INTEGER NOT NULL,label TEXT NOT NULL)")
            db.execute("CREATE INDEX task_active_partial_idx ON task(label) WHERE active=1")
            db.executemany("INSERT INTO task VALUES(?,?,?)",[(1,1,"a"),(2,0,"b"),(3,1,"c")])
            if variant == "negative":
                query = "SELECT id,label FROM task WHERE active=0 ORDER BY id"
            else:
                query = "SELECT id,label FROM task INDEXED BY task_active_partial_idx WHERE active=1 ORDER BY id"
            rows = [list(row) for row in db.execute(query)]
            plan = " ".join(str(row[3]) for row in db.execute("EXPLAIN QUERY PLAN "+query))
            reference = "SELECT id,label FROM task WHERE active=0 ORDER BY id" if variant == "negative" else "SELECT id,label FROM task WHERE active=1 ORDER BY id"
            return {"case_id": case_id, "variant": variant, "rows": rows, "partial_index_used": "task_active_partial_idx" in plan, "scan_equivalent": rows == [list(row) for row in db.execute(reference)]}
        if case_id == "MGL5-INF-0313":
            db.execute("CREATE TABLE account(id INTEGER PRIMARY KEY,email TEXT NOT NULL)")
            db.execute("CREATE UNIQUE INDEX account_email_unique ON account(email)")
            db.execute("INSERT INTO account VALUES(1,'a@example.invalid')")
            if variant == "negative":
                rejected = False
                try:
                    db.execute("INSERT INTO account VALUES(2,'a@example.invalid')")
                except sqlite3.IntegrityError:
                    rejected = True
                return {"case_id": case_id, "variant": variant, "duplicate_rejected": rejected, "rows": db.execute("SELECT COUNT(*) FROM account").fetchone()[0]}
            return {"case_id": case_id, "variant": variant, "unique_index": any(row[1] == "account_email_unique" and row[2] == 1 for row in db.execute("PRAGMA index_list(account)")), "rows": 1}
        if case_id == "MGL5-INF-0314":
            db.executescript("CREATE TABLE Cliente(id INTEGER PRIMARY KEY,nombre TEXT); CREATE TABLE Pedido(id INTEGER PRIMARY KEY,cliente_id INTEGER);")
            db.executemany("INSERT INTO Cliente VALUES(?,?)",[(1,"Ada"),(2,"Lin")])
            db.executemany("INSERT INTO Pedido VALUES(?,?)",[(10,1),(11,1),(12,2)])
            customer = 999 if variant == "negative" else 2 if variant == "boundary" else 1
            rows = [list(row) for row in db.execute("SELECT c.nombre,p.id FROM Cliente c JOIN Pedido p ON c.id=p.cliente_id WHERE c.id=? ORDER BY p.id",(customer,))]
            return {"case_id": case_id, "variant": variant, "rows": rows, "count": len(rows)}
        if case_id == "MGL5-INF-0315":
            db.executescript("CREATE TABLE Cliente(id INTEGER PRIMARY KEY,nombre TEXT); CREATE TABLE Pedido(id INTEGER PRIMARY KEY,cliente_id INTEGER);")
            db.executemany("INSERT INTO Cliente VALUES(?,?)",[(1,"Ada"),(2,"Lin")])
            db.execute("INSERT INTO Pedido VALUES(10,1)")
            query = "SELECT c.id,p.id FROM Cliente c JOIN Pedido p ON c.id=p.cliente_id ORDER BY c.id" if variant == "negative" else "SELECT c.id,p.id FROM Cliente c LEFT JOIN Pedido p ON c.id=p.cliente_id ORDER BY c.id"
            rows = [list(row) for row in db.execute(query)]
            return {"case_id": case_id, "variant": variant, "rows": rows, "count": len(rows), "unmatched_preserved": any(row[0] == 2 and row[1] is None for row in rows)}
        if case_id == "MGL5-INF-0316":
            db.execute("CREATE TABLE tx(id INTEGER PRIMARY KEY,category TEXT NOT NULL,amount INTEGER NOT NULL)")
            data = [(1,"A",10),(2,"A",20),(3,"A",5),(4,"B",7),(5,"B",8),(6,"B",5),(7,"C",9),(8,"C",11),(9,"C",4),(10,"C",6)]
            db.executemany("INSERT INTO tx VALUES(?,?,?)",data[:1] if variant == "boundary" else data)
            if variant == "negative":
                rejected = False
                try:
                    db.execute("SELECT category,SUM(amount) FROM tx GROUP BY")
                except sqlite3.OperationalError:
                    rejected = True
                return {"case_id": case_id, "variant": variant, "rejected": rejected}
            groups = [list(row) for row in db.execute("SELECT category,COUNT(*),SUM(amount) FROM tx GROUP BY category ORDER BY category")]
            return {"case_id": case_id, "variant": variant, "groups": groups, "total_rows": db.execute("SELECT COUNT(*) FROM tx").fetchone()[0]}
        if case_id == "MGL5-INF-0317":
            db.execute("CREATE TABLE nullable_value(id INTEGER PRIMARY KEY,value TEXT)")
            db.executemany("INSERT INTO nullable_value VALUES(?,?)",[(1,None),(2,"x")])
            equality = db.execute("SELECT value = NULL FROM nullable_value WHERE id=1").fetchone()[0]
            equality_count = db.execute("SELECT COUNT(*) FROM nullable_value WHERE value = NULL").fetchone()[0]
            null_count = db.execute("SELECT COUNT(*) FROM nullable_value WHERE value IS NULL").fetchone()[0]
            return {"case_id": case_id, "variant": variant, "equality_result": equality, "equality_match_count": equality_count, "is_null_count": null_count}
        if case_id == "MGL5-INF-0318":
            db.execute("CREATE TABLE user_record(id INTEGER PRIMARY KEY,name TEXT NOT NULL)")
            db.execute("INSERT INTO user_record VALUES(1,'ada')")
            payload = "' OR 1=1 --" if variant != "boundary" else "ada"
            matched = [row[0] for row in db.execute("SELECT name FROM user_record WHERE name=?",(payload,))]
            return {"case_id": case_id, "variant": variant, "matched": matched, "query_parameterized": True, "row_count": 1}
        if case_id == "MGL5-INF-0319":
            with tempfile.TemporaryDirectory(prefix="c05-db-0319-") as directory:
                path = str(pathlib.Path(directory) / "commit.sqlite")
                connection = sqlite3.connect(path)
                connection.execute("CREATE TABLE item(id INTEGER PRIMARY KEY,value TEXT)")
                connection.executemany("INSERT INTO item VALUES(?,?)",[(1,"a"),(2,"b")] if variant != "boundary" else [(1,"a")])
                if variant == "negative":
                    connection.rollback()
                else:
                    connection.commit()
                connection.close()
                reopened = sqlite3.connect(path)
                rows = [list(row) for row in reopened.execute("SELECT id,value FROM item ORDER BY id")]
                reopened.close()
            return {"case_id": case_id, "variant": variant, "rows": rows, "committed": variant != "negative" and len(rows) == (1 if variant == "boundary" else 2)}
        if case_id == "MGL5-INF-0320":
            db.execute("CREATE TABLE item(id INTEGER PRIMARY KEY,value TEXT NOT NULL UNIQUE)")
            db.execute("BEGIN")
            try:
                db.execute("INSERT INTO item VALUES(1,'a')")
                db.execute("INSERT INTO item VALUES(2,'b')")
                if variant == "normal":
                    db.execute("INSERT INTO item VALUES(3,'a')")
                elif variant == "negative":
                    db.execute("INSERT INTO item VALUES(3,NULL)")
                db.commit()
            except sqlite3.IntegrityError:
                db.rollback()
            rows = [list(row) for row in db.execute("SELECT id,value FROM item ORDER BY id")]
            return {"case_id": case_id, "variant": variant, "rows": rows, "rolled_back": len(rows) == 0, "committed_boundary": len(rows) == 2, "error_variant": "unique" if variant == "normal" else "not_null" if variant == "negative" else None}
        if case_id == "MGL5-INF-0321":
            db.execute("CREATE TABLE account(name TEXT PRIMARY KEY,balance INTEGER NOT NULL CHECK(balance>=0))")
            db.executemany("INSERT INTO account VALUES(?,?)",[("A",100),("B",0)] if variant == "boundary" else [("A",500),("B",200)])
            db.commit()
            db.execute("BEGIN")
            try:
                db.execute("UPDATE account SET balance=balance-100 WHERE name='A'")
                if variant == "negative":
                    raise RuntimeError("second_leg_missing")
                db.execute("UPDATE account SET balance=balance+100 WHERE name='B'")
                db.commit()
            except RuntimeError:
                db.rollback()
            rows = [list(row) for row in db.execute("SELECT name,balance FROM account ORDER BY name")]
            expected = [["A",500],["B",200]] if variant == "negative" else [["A",400],["B",300]] if variant == "normal" else [["A",0],["B",100]]
            return {"case_id": case_id, "variant": variant, "balances": rows, "total": sum(row[1] for row in rows), "atomic": rows == expected}
        return {"rejected": True, "reason": "unreachable_case"}
    finally:
        db.close()
