"""Isolated SQLite-backed relational-schema and constraint probes for D07."""
from __future__ import annotations

import sqlite3


_CASES = {
    "MGL5-INF-0301", "MGL5-INF-0302", "MGL5-INF-0303", "MGL5-INF-0304",
    "MGL5-INF-0305", "MGL5-INF-0306", "MGL5-INF-0307", "MGL5-INF-0309",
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
        return {"rejected": True, "reason": "unreachable_case"}
    finally:
        db.close()
