#!/usr/bin/env python3
"""Read-only, fixed-query observer for the CUSTOSZ V12 Kitty terminal."""
from __future__ import annotations
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

DB = Path("/var/lib/custosz/custoszv12.sqlite3")
REPORTS = Path("/var/lib/custosz/reports")
SOURCE_REPORTS = Path("/opt/louksna/source-snapshot/missions/training-alta-resolucion-20261123/s3/reports")
CAMPAIGN = "LOUKSNA_METAGENTE_FIRST_20261123"
MODES = {"--summary", "--conditions", "--queue", "--training", "--evidence", "--continuity"}

def emit(value: dict) -> None:
    print(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2))

def db_read():
    if not DB.is_file():
        return None
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=3)
    con.row_factory = sqlite3.Row
    return con

def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None

def run(mode: str) -> dict:
    con = db_read()
    if con is None:
        return {"status": "NOT_INITIALIZED", "campaign_id": CAMPAIGN, "database_present": False}
    try:
        table = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='v12_campaigns'").fetchone()
        if not table:
            return {"status": "NOT_INITIALIZED", "campaign_id": CAMPAIGN, "database_present": True}
        campaign = con.execute(
            "SELECT campaign_id,state,counter,version,updated_at FROM v12_campaigns WHERE campaign_id=?",
            (CAMPAIGN,)).fetchone()
        if campaign is None and mode in {"--summary","--conditions","--queue","--continuity"}:
            return {"status":"NOT_INITIALIZED","campaign_id":CAMPAIGN,"database_present":True}
        if mode == "--summary":
            tasks = {r["state"]: r["n"] for r in con.execute(
                "SELECT state,COUNT(*) n FROM v12_tasks WHERE campaign_id=? GROUP BY state", (CAMPAIGN,))}
            failures = {r["state"]: r["n"] for r in con.execute(
                "SELECT state,COUNT(*) n FROM v12_failures WHERE campaign_id=? GROUP BY state", (CAMPAIGN,))}
            return {"status": "PASS", "campaign": dict(campaign) if campaign else None,
                    "task_counts": tasks, "failure_counts": failures}
        if mode == "--conditions":
            rows = [dict(r) for r in con.execute(
                "SELECT ordinal,condition_id,state,updated_at FROM v12_conditions WHERE campaign_id=? ORDER BY ordinal",
                (CAMPAIGN,))]
            return {"status": "PASS", "campaign_id": CAMPAIGN, "conditions": rows}
        if mode == "--queue":
            rows = [dict(r) for r in con.execute(
                "SELECT state,intensity,COUNT(*) n FROM v12_tasks WHERE campaign_id=? GROUP BY state,intensity ORDER BY state,intensity",
                (CAMPAIGN,))]
            return {"status": "PASS", "campaign_id": CAMPAIGN, "queue": rows}
        if mode == "--continuity":
            lease = con.execute(
                "SELECT owner_id,fencing_token,lease_until,updated_at FROM v11_leases WHERE mission_id=?",
                (CAMPAIGN,)).fetchone()
            checkpoints = con.execute(
                "SELECT condition_id,MAX(sequence) sequence,MAX(created_at) created_at FROM v12_checkpoints WHERE campaign_id=? GROUP BY condition_id ORDER BY condition_id",
                (CAMPAIGN,)).fetchall()
            return {"status": "PASS", "campaign_id": CAMPAIGN,
                    "lease": dict(lease) if lease else None, "checkpoints": [dict(r) for r in checkpoints]}
        if mode == "--training":
            names = ("METAGENTE_LUNA_CERTIFICATION.json", "METAGENTE_LUNA_CERTIFICATION_MANIFEST.json",
                     "METAGENTE_LUNA_INDEPENDENT_VALIDATION.json")
            values = {}
            for name in names:
                path = SOURCE_REPORTS / name
                data = read_json(path)
                values[name] = {"present": data is not None,
                                "status": data.get("status") if data else None,
                                "sha256": __import__("hashlib").sha256(path.read_bytes()).hexdigest() if data else None}
            complete = all(item["present"] for item in values.values())
            return {"status": "PASS" if complete else "NOT_INITIALIZED",
                    "training_artifacts": values}
        if mode == "--evidence":
            rows = []
            for root in (REPORTS, SOURCE_REPORTS):
                if root.exists():
                    for path in root.glob("C*.json"):
                        try:
                            st = path.stat()
                            rows.append({"name": path.name, "mtime": st.st_mtime, "bytes": st.st_size,
                                         "source": "runtime" if root == REPORTS else "snapshot"})
                        except OSError:
                            pass
            rows.sort(key=lambda x: x["mtime"], reverse=True)
            return {"status": "PASS", "latest_evidence": rows[:30]}
        raise ValueError("OBSERVER_MODE_NOT_ALLOWED")
    finally:
        con.close()

def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in MODES:
        emit({"status": "DENIED", "reason": "ONLY_FIXED_READ_ONLY_QUERIES_ALLOWED",
              "allowed_modes": sorted(MODES)})
        return 2
    emit(run(sys.argv[1]))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
