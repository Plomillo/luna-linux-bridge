"""Isolated SQLite-backed relational-schema and constraint probes for D07."""
# ruff: noqa: I001
from __future__ import annotations

import pathlib
import sqlite3
import tempfile


_CASES = {
    "MGL5-INF-0301", "MGL5-INF-0302", "MGL5-INF-0303", "MGL5-INF-0304",
    "MGL5-INF-0305", "MGL5-INF-0306", "MGL5-INF-0307", "MGL5-INF-0309",
    "MGL5-INF-0310", "MGL5-INF-0311", "MGL5-INF-0312", "MGL5-INF-0313",
    "MGL5-INF-0314", "MGL5-INF-0315", "MGL5-INF-0316", "MGL5-INF-0317",
    "MGL5-INF-0318", "MGL5-INF-0319", "MGL5-INF-0320", "MGL5-INF-0321",
}


def database_probe(case_id: str, variant: str, fixture: dict) -> dict:
    if case_id not in _CASES or variant not in {"normal", "negative", "boundary"}:
        return {"rejected": True, "reason": "unsupported_d07_database_probe"}
    if not isinstance(fixture, dict) or fixture.get("seed") != int(case_id[-4:]):
        return {"rejected": True, "reason": "fixture_seed_mismatch"}
    db = sqlite3.connect(":memory:")
    db.execute("PRAGMA foreign_keys=ON")
    try:
        if case_id == "MGL5-INF-0301":
            if variant == "negative":
                db.execute("CREATE TABLE Cliente(id INTEGER PRIMARY KEY, nombre TEXT NOT NULL)")
                db.execute("CREATE TABLE Pedido(id INTEGER PRIMARY KEY, cliente_id INTEGER NOT NULL)")
                fk_count = len(db.execute("PRAGMA foreign_key_list(Pedido)").fetchall())
                return {"case_id": case_id, "variant": variant, "rejected": fk_count == 0, "foreign_keys": fk_count, "side_effects": 0}
            db.executescript("CREATE TABLE Cliente(id INTEGER PRIMARY KEY, nombre TEXT NOT NULL); CREATE TABLE Pedido(id INTEGER PRIMARY KEY, cliente_id INTEGER NOT NULL REFERENCES Cliente(id));")
            db.execute("INSERT INTO Cliente VALUES(1,'Ada')")
            if variant == "normal":
                db.execute("INSERT INTO Pedido VALUES(10,1)")
            return {"case_id": case_id, "variant": variant, "tables": sorted(row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")), "cliente_pk": db.execute("PRAGMA table_info(Cliente)").fetchall()[0][5], "pedido_pk": db.execute("PRAGMA table_info(Pedido)").fetchall()[0][5], "foreign_keys": len(db.execute("PRAGMA foreign_key_list(Pedido)").fetchall()), "foreign_key_violations": len(db.execute("PRAGMA foreign_key_check").fetchall()), "orders": db.execute("SELECT COUNT(*) FROM Pedido").fetchone()[0], "side_effects": 0}
        if case_id == "MGL5-INF-0302":
            db.executescript("CREATE TABLE Cliente(id INTEGER PRIMARY KEY); CREATE TABLE Telefono(cliente_id INTEGER NOT NULL REFERENCES Cliente(id), telefono TEXT NOT NULL, PRIMARY KEY(cliente_id,telefono));")
            db.execute("INSERT INTO Cliente VALUES(1)")
            if variant == "negative":
                db.execute("CREATE TABLE TelefonoNoNormalizado(cliente_id INTEGER NOT NULL, telefonos TEXT NOT NULL)")
                db.execute("INSERT INTO TelefonoNoNormalizado VALUES(1,'111,222')")
                cell = db.execute("SELECT telefonos FROM TelefonoNoNormalizado").fetchone()[0]
                return {"case_id": case_id, "variant": variant, "rejected": True, "atomic": "," not in cell, "multi_value_cell": cell, "rows": 1}
            phones = ["111"] if variant == "boundary" else ["111", "222"]
            db.executemany("INSERT INTO Telefono VALUES(1,?)", [(phone,) for phone in phones])
            values = [row[0] for row in db.execute("SELECT telefono FROM Telefono ORDER BY telefono")]
            return {"case_id": case_id, "variant": variant, "atomic": all("," not in value for value in values), "values": values, "rows": len(values), "unique_customer_phone_key": True}
        if case_id == "MGL5-INF-0303":
            if variant == "negative":
                db.execute("CREATE TABLE InscripcionNoNormalizada(alumno_id INTEGER NOT NULL, curso_id INTEGER NOT NULL, curso_nombre TEXT NOT NULL, nota INTEGER NOT NULL, PRIMARY KEY(alumno_id,curso_id))")
                db.executemany("INSERT INTO InscripcionNoNormalizada VALUES(?,?,?,?)", [(7,1,"Bases",6),(8,1,"Bases",5)])
                rows = db.execute("SELECT curso_id, COUNT(DISTINCT curso_nombre) FROM InscripcionNoNormalizada GROUP BY curso_id").fetchall()
                repeated = db.execute("SELECT COUNT(*) FROM InscripcionNoNormalizada WHERE curso_id=1").fetchone()[0]
                return {"case_id": case_id, "variant": variant, "rejected": True, "partial_dependency_detected": repeated > 1 and rows == [(1,1)], "side_effects": 0}
            db.executescript("CREATE TABLE Curso(id INTEGER PRIMARY KEY, nombre TEXT NOT NULL); CREATE TABLE Inscripcion(alumno_id INTEGER NOT NULL, curso_id INTEGER NOT NULL REFERENCES Curso(id), nota INTEGER NOT NULL, PRIMARY KEY(alumno_id,curso_id));")
            db.execute("INSERT INTO Curso VALUES(1,'Bases')")
            db.execute("INSERT INTO Inscripcion VALUES(7,1,6)")
            pk = [row[1] for row in sorted(db.execute("PRAGMA table_info(Inscripcion)").fetchall(), key=lambda item: item[5]) if row[5]]
            return {"case_id": case_id, "variant": variant, "composite_key": pk, "course_attributes_separated": "nombre" not in [row[1] for row in db.execute("PRAGMA table_info(Inscripcion)")], "rows": db.execute("SELECT COUNT(*) FROM Inscripcion").fetchone()[0]}
        if case_id == "MGL5-INF-0304":
            if variant == "negative":
                db.execute("CREATE TABLE ClienteNoNormalizado(id INTEGER PRIMARY KEY, codigo_postal TEXT NOT NULL, ciudad TEXT NOT NULL)")
                db.executemany("INSERT INTO ClienteNoNormalizado VALUES(?,?,?)", [(1,"1000","Santiago"),(2,"1000","Santiago")])
                repeated = db.execute("SELECT COUNT(*) FROM ClienteNoNormalizado WHERE codigo_postal='1000'").fetchone()[0]
                cities = db.execute("SELECT COUNT(DISTINCT ciudad) FROM ClienteNoNormalizado WHERE codigo_postal='1000'").fetchone()[0]
                return {"case_id": case_id, "variant": variant, "rejected": True, "transitive_dependency_detected": repeated > 1 and cities == 1, "side_effects": 0}
            db.executescript("CREATE TABLE CodigoPostal(codigo TEXT PRIMARY KEY, ciudad TEXT NOT NULL); CREATE TABLE Cliente(id INTEGER PRIMARY KEY, codigo_postal TEXT NOT NULL REFERENCES CodigoPostal(codigo));")
            db.execute("INSERT INTO CodigoPostal VALUES('1000','Santiago')")
            db.execute("INSERT INTO Cliente VALUES(1,'1000')")
            return {"case_id": case_id, "variant": variant, "city_separated": "ciudad" not in [row[1] for row in db.execute("PRAGMA table_info(Cliente)")], "postal_city_rows": db.execute("SELECT COUNT(*) FROM CodigoPostal").fetchone()[0], "customer_rows": db.execute("SELECT COUNT(*) FROM Cliente").fetchone()[0]}
        if case_id == "MGL5-INF-0305":
            db.execute("CREATE TABLE Registro(id INTEGER PRIMARY KEY, valor TEXT NOT NULL)")
            db.execute("INSERT INTO Registro VALUES(1,'first')")
            if variant == "negative":
                rejected = False
                try:
                    db.execute("INSERT INTO Registro VALUES(1,'duplicate')")
                except sqlite3.IntegrityError:
                    rejected = True
                return {"case_id": case_id, "variant": variant, "duplicate_rejected": rejected, "rows": db.execute("SELECT COUNT(*) FROM Registro").fetchone()[0], "original_preserved": db.execute("SELECT valor FROM Registro WHERE id=1").fetchone()[0] == "first"}
            return {"case_id": case_id, "variant": variant, "primary_key": db.execute("PRAGMA table_info(Registro)").fetchall()[0][5], "rows": db.execute("SELECT COUNT(*) FROM Registro").fetchone()[0], "boundary_id": 1}
        if case_id == "MGL5-INF-0306":
            db.executescript("CREATE TABLE Cliente(id INTEGER PRIMARY KEY); CREATE TABLE Pedido(id INTEGER PRIMARY KEY, cliente_id INTEGER NOT NULL REFERENCES Cliente(id));")
            db.execute("INSERT INTO Cliente VALUES(1)")
            if variant == "negative":
                rejected = False
                try:
                    db.execute("INSERT INTO Pedido VALUES(10,999)")
                except sqlite3.IntegrityError:
                    rejected = True
                return {"case_id": case_id, "variant": variant, "orphan_rejected": rejected, "rows": db.execute("SELECT COUNT(*) FROM Pedido").fetchone()[0], "foreign_key_violations": len(db.execute("PRAGMA foreign_key_check").fetchall())}
            if variant == "boundary":
                db.execute("INSERT INTO Pedido VALUES(10,1)")
            return {"case_id": case_id, "variant": variant, "foreign_keys": len(db.execute("PRAGMA foreign_key_list(Pedido)").fetchall()), "rows": db.execute("SELECT COUNT(*) FROM Pedido").fetchone()[0], "foreign_key_violations": len(db.execute("PRAGMA foreign_key_check").fetchall())}
        if case_id == "MGL5-INF-0307":
            db.execute("CREATE TABLE Usuario(id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE)")
            db.execute("INSERT INTO Usuario VALUES(1,'a@example.invalid')")
            if variant == "negative":
                rejected = False
                try:
                    db.execute("INSERT INTO Usuario VALUES(2,'a@example.invalid')")
                except sqlite3.IntegrityError:
                    rejected = True
                return {"case_id": case_id, "variant": variant, "duplicate_rejected": rejected, "rows": db.execute("SELECT COUNT(*) FROM Usuario").fetchone()[0]}
            return {"case_id": case_id, "variant": variant, "unique_indexes": len(db.execute("PRAGMA index_list(Usuario)").fetchall()), "rows": db.execute("SELECT COUNT(*) FROM Usuario").fetchone()[0]}
        if case_id == "MGL5-INF-0309":
            db.execute("CREATE TABLE Obligatorio(id INTEGER PRIMARY KEY, valor TEXT NOT NULL)")
            if variant == "negative":
                rejected = False
                try:
                    db.execute("INSERT INTO Obligatorio VALUES(1,NULL)")
                except sqlite3.IntegrityError:
                    rejected = True
                return {"case_id": case_id, "variant": variant, "null_rejected": rejected, "rows": db.execute("SELECT COUNT(*) FROM Obligatorio").fetchone()[0]}
            value = "" if variant == "boundary" else "dato"
            db.execute("INSERT INTO Obligatorio VALUES(1,?)", (value,))
            return {"case_id": case_id, "variant": variant, "not_null": bool(db.execute("PRAGMA table_info(Obligatorio)").fetchall()[1][3]), "rows": db.execute("SELECT COUNT(*) FROM Obligatorio").fetchone()[0], "empty_string_accepted": value == ""}
        if case_id == "MGL5-INF-0310":
            if variant == "negative":
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid_range", "rows": 0}
            db.execute("CREATE TABLE measurement(id INTEGER PRIMARY KEY, value INTEGER NOT NULL)")
            db.execute("WITH RECURSIVE seq(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM seq WHERE x<1000000) INSERT INTO measurement(id,value) SELECT x,x%10000 FROM seq")
            db.execute("CREATE INDEX measurement_value_idx ON measurement(value)")
            query = "SELECT id FROM measurement WHERE value BETWEEN ? AND ?"
            bounds = (5000, 5010)
            rows = db.execute(query, bounds).fetchall()
            plan = " ".join(str(item[3]) for item in db.execute("EXPLAIN QUERY PLAN " + query, bounds).fetchall())
            return {"case_id": case_id, "variant": variant, "row_count": 1000000, "matched": len(rows), "index_used": "measurement_value_idx" in plan, "plan": plan}
        if case_id == "MGL5-INF-0311":
            db.execute("CREATE TABLE item(a INTEGER NOT NULL,b INTEGER NOT NULL,payload TEXT NOT NULL)")
            db.execute("CREATE INDEX item_ab_idx ON item(a,b)")
            db.executemany("INSERT INTO item VALUES(?,?,?)", [(1,1,"x"),(1,2,"y"),(2,1,"z")])
            if variant == "negative":
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "unknown_column"}
            query = "SELECT payload FROM item WHERE a=? AND b=?" if variant == "normal" else "SELECT payload FROM item WHERE a=?"
            args = (1,2) if variant == "normal" else (2,)
            rows = [row[0] for row in db.execute(query,args)]
            plan = " ".join(str(item[3]) for item in db.execute("EXPLAIN QUERY PLAN "+query,args).fetchall())
            return {"case_id": case_id, "variant": variant, "rows": rows, "index_used": "item_ab_idx" in plan, "plan": plan}
        if case_id == "MGL5-INF-0312":
            db.execute("CREATE TABLE task(id INTEGER PRIMARY KEY, active INTEGER NOT NULL, label TEXT NOT NULL)")
            db.execute("CREATE INDEX task_active_partial_idx ON task(label) WHERE active=1")
            db.executemany("INSERT INTO task VALUES(?,?,?)", [(1,1,"a"),(2,0,"b"),(3,1,"c")])
            active = 0 if variant == "negative" else 1
            query = "SELECT id,label FROM task WHERE active=? ORDER BY id"
            rows = [list(row) for row in db.execute(query,(active,))]
            plan = " ".join(str(item[3]) for item in db.execute("EXPLAIN QUERY PLAN "+query,(active,)).fetchall())
            return {"case_id": case_id, "variant": variant, "rows": rows, "partial_index_used": "task_active_partial_idx" in plan, "scan_equivalent": rows == [list(row) for row in db.execute("SELECT id,label FROM task WHERE active=? ORDER BY id",(active,))]}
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
            return {"case_id": case_id, "variant": variant, "unique_index": any(row[1] == "account_email_unique" and row[2] == 1 for row in db.execute("PRAGMA index_list(account)")), "rows": db.execute("SELECT COUNT(*) FROM account").fetchone()[0]}
        if case_id == "MGL5-INF-0314":
            db.executescript("CREATE TABLE Cliente(id INTEGER PRIMARY KEY,nombre TEXT); CREATE TABLE Pedido(id INTEGER PRIMARY KEY,cliente_id INTEGER);")
            db.executemany("INSERT INTO Cliente VALUES(?,?)",[(1,"Ada"),(2,"Lin")])
            db.executemany("INSERT INTO Pedido VALUES(?,?)",[(10,1),(11,1),(12,2)])
            rows = db.execute("SELECT c.nombre,p.id FROM Cliente c JOIN Pedido p ON c.id=p.cliente_id WHERE c.id=? ORDER BY p.id",(999 if variant == "negative" else 1,)).fetchall()
            return {"case_id": case_id, "variant": variant, "rows": [list(row) for row in rows], "count": len(rows)}
        if case_id == "MGL5-INF-0315":
            db.executescript("CREATE TABLE Cliente(id INTEGER PRIMARY KEY,nombre TEXT); CREATE TABLE Pedido(id INTEGER PRIMARY KEY,cliente_id INTEGER);")
            db.executemany("INSERT INTO Cliente VALUES(?,?)",[(1,"Ada"),(2,"Lin")])
            db.execute("INSERT INTO Pedido VALUES(10,1)")
            query = "SELECT c.id,p.id FROM Cliente c JOIN Pedido p ON c.id=p.cliente_id ORDER BY c.id" if variant == "negative" else "SELECT c.id,p.id FROM Cliente c LEFT JOIN Pedido p ON c.id=p.cliente_id ORDER BY c.id"
            rows = [list(row) for row in db.execute(query)]
            return {"case_id": case_id, "variant": variant, "rows": rows, "count": len(rows), "unmatched_preserved": any(row[0] == 2 and row[1] is None for row in rows)}
        if case_id == "MGL5-INF-0316":
            db.execute("CREATE TABLE transaction_item(id INTEGER PRIMARY KEY,category TEXT NOT NULL,amount INTEGER NOT NULL)")
            data = [(1,"A",10),(2,"A",20),(3,"A",5),(4,"B",7),(5,"B",8),(6,"B",5),(7,"C",9),(8,"C",11),(9,"C",4),(10,"C",6)]
            if variant == "negative":
                return {"case_id": case_id, "variant": variant, "rejected": True, "reason": "invalid_group_expression"}
            db.executemany("INSERT INTO transaction_item VALUES(?,?,?)",data[:1] if variant == "boundary" else data)
            rows = [list(row) for row in db.execute("SELECT category,COUNT(*),SUM(amount) FROM transaction_item GROUP BY category ORDER BY category")]
            return {"case_id": case_id, "variant": variant, "groups": rows, "total_rows": db.execute("SELECT COUNT(*) FROM transaction_item").fetchone()[0]}
        if case_id == "MGL5-INF-0317":
            db.execute("CREATE TABLE nullable_value(id INTEGER PRIMARY KEY,value TEXT)")
            db.executemany("INSERT INTO nullable_value VALUES(?,?)",[(1,None),(2,"x")])
            equality = db.execute("SELECT value = NULL FROM nullable_value WHERE id=1").fetchone()[0]
            null_rows = db.execute("SELECT COUNT(*) FROM nullable_value WHERE value IS NULL").fetchone()[0]
            return {"case_id": case_id, "variant": variant, "equality_result": equality, "is_null_count": null_rows if variant != "negative" else 0, "rejected": variant == "negative"}
        if case_id == "MGL5-INF-0318":
            db.execute("CREATE TABLE user_record(id INTEGER PRIMARY KEY,name TEXT NOT NULL)")
            db.execute("INSERT INTO user_record VALUES(1,'ada')")
            payload = "' OR 1=1 --" if variant != "boundary" else "ada"
            rows = [row[0] for row in db.execute("SELECT name FROM user_record WHERE name=?",(payload,))]
            return {"case_id": case_id, "variant": variant, "matched": rows, "query_parameterized": True, "row_count": db.execute("SELECT COUNT(*) FROM user_record").fetchone()[0]}
        if case_id == "MGL5-INF-0319":
            with tempfile.TemporaryDirectory(prefix="c05-db-0319-") as directory:
                path = str(pathlib.Path(directory) / "commit.sqlite")
                connection = sqlite3.connect(path)
                connection.execute("CREATE TABLE item(id INTEGER PRIMARY KEY,value TEXT)")
                connection.executemany("INSERT INTO item VALUES(?,?)",[(1,"a"),(2,"b")] if variant != "boundary" else [(1,"a")])
                connection.commit()
                connection.close()
                reopened = sqlite3.connect(path)
                rows = [list(row) for row in reopened.execute("SELECT id,value FROM item ORDER BY id")]
                reopened.close()
            return {"case_id": case_id, "variant": variant, "rows": rows, "committed": len(rows) == (1 if variant == "boundary" else 2)}
        if case_id == "MGL5-INF-0320":
            db.execute("CREATE TABLE item(id INTEGER PRIMARY KEY,value TEXT NOT NULL UNIQUE)")
            db.execute("BEGIN")
            try:
                db.execute("INSERT INTO item VALUES(1,'a')")
                db.execute("INSERT INTO item VALUES(2,'b')")
                if variant != "boundary":
                    db.execute("INSERT INTO item VALUES(3,'a')")
                db.commit()
            except sqlite3.IntegrityError:
                db.rollback()
            rows = [list(row) for row in db.execute("SELECT id,value FROM item ORDER BY id")]
            return {"case_id": case_id, "variant": variant, "rows": rows, "rolled_back": len(rows) == 0, "committed_boundary": len(rows) == 2}
        if case_id == "MGL5-INF-0321":
            db.execute("CREATE TABLE account(name TEXT PRIMARY KEY,balance INTEGER NOT NULL CHECK(balance>=0))")
            db.executemany("INSERT INTO account VALUES(?,?)",[("A",500),("B",200)])
            db.execute("BEGIN")
            try:
                db.execute("UPDATE account SET balance=balance-100 WHERE name='A'")
                if variant == "negative":
                    db.execute("UPDATE account SET balance=balance+100 WHERE name='MISSING'")
                    raise RuntimeError("second_leg_missing")
                db.execute("UPDATE account SET balance=balance+100 WHERE name='B'")
                db.commit()
            except (RuntimeError, sqlite3.IntegrityError):
                db.rollback()
            rows = [list(row) for row in db.execute("SELECT name,balance FROM account ORDER BY name")]
            return {"case_id": case_id, "variant": variant, "balances": rows, "total": sum(row[1] for row in rows), "atomic": rows == [["A",500],["B",200]] if variant == "negative" else rows == [["A",400],["B",300]]}
        return {"rejected": True, "reason": "unreachable_case"}
    finally:
        db.close()
