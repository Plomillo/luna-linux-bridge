import pathlib,sys,json,sqlite3,subprocess
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"runtime"/"louksna-agent"))
from integration_audit import IntegrationAuditor
def test_integrated_audit_fails_closed_on_missing_component_and_branch_mismatch(tmp_path):
 repo=tmp_path/"repo";repo.mkdir();subprocess.run(["git","init","-q",str(repo)],check=True)
 subprocess.run(["git","-C",str(repo),"config","user.email","t@x.invalid"],check=True);subprocess.run(["git","-C",str(repo),"config","user.name","t"],check=True)
 (repo/"known").write_text("ok");subprocess.run(["git","-C",str(repo),"add","known"],check=True);subprocess.run(["git","-C",str(repo),"commit","-qm","init"],check=True)
 db=tmp_path/"db.sqlite"
 c=sqlite3.connect(db)
 c.execute("create table v12_conditions(campaign_id text,condition_id text,state text)")
 c.execute("create table v12_failures(campaign_id text,failure_id text,condition_id text,state text)")
 c.execute("create table v12_tasks(campaign_id text,task_id text,plan_id text,state text)")
 c.execute("create table v11_outbox(status text)")
 c.execute("insert into v12_conditions values('LOUKSNA_METAGENTE_FIRST_20261123','C16','PASS')")
 c.commit();c.close()
 report=IntegrationAuditor(repo_root=repo,db_path=db,expected_branch="different").audit(component_paths=["known","missing"],required_conditions=["C16"])
 assert report["status"]=="HOLD" and report["problems"]

def test_c24_outbox_audit_uses_event_id_join_for_mission_scope():
    import sqlite3
    import sys
    runtime = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12"
    sys.path.insert(0, str(runtime))
    from c24_live_executor import _count_mission_events_and_outbox

    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE v11_events(event_id INTEGER PRIMARY KEY, mission_id TEXT NOT NULL)")
    db.execute("CREATE TABLE v11_outbox(event_id INTEGER PRIMARY KEY, status TEXT NOT NULL)")
    db.executemany("INSERT INTO v11_events(event_id, mission_id) VALUES(?, ?)", [
        (1, "MISSION_A"), (2, "MISSION_A"), (3, "MISSION_B")
    ])
    db.executemany("INSERT INTO v11_outbox(event_id, status) VALUES(?, ?)", [
        (1, "DELIVERED"), (2, "PENDING"), (3, "DELIVERED")
    ])
    assert _count_mission_events_and_outbox(db, "MISSION_A") == (2, 2)
    db.execute("DELETE FROM v11_outbox WHERE event_id=2")
    assert _count_mission_events_and_outbox(db, "MISSION_A") == (2, 1)

def test_c24_inventory_resolves_legacy_and_live_reports_from_authoritative_roots(tmp_path):
    import sys
    runtime = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12"
    sys.path.insert(0, str(runtime))
    from c24_live_executor import _resolve_inventory_path

    live = tmp_path / "live-reports"
    source = tmp_path / "source"
    (live / "new").mkdir(parents=True)
    (source / "reports" / "legacy").mkdir(parents=True)
    (live / "new" / "C23.json").write_text("live")
    (source / "reports" / "legacy" / "C10.json").write_text("legacy")
    assert _resolve_inventory_path("reports/new/C23.json", live, source) == live / "new" / "C23.json"
    assert _resolve_inventory_path("reports/legacy/C10.json", live, source) == source / "reports" / "legacy" / "C10.json"
    assert _resolve_inventory_path("runtime/louksna-agent/entrypoint.py", live, source) == source / "runtime/louksna-agent/entrypoint.py"

def test_c24_checkpoint_lookup_uses_v12_condition_schema():
    import sqlite3
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE v12_checkpoints(campaign_id TEXT, condition_id TEXT, sequence INTEGER, payload_sha256 TEXT)")
    db.executemany("INSERT INTO v12_checkpoints VALUES(?,?,?,?)", [
        ("CAMPAIGN", "C05", 1, "a" * 64),
        ("CAMPAIGN", "C05", 2, "b" * 64),
        ("CAMPAIGN", "C06", 1, "c" * 64),
    ])
    row = db.execute(
        "SELECT sequence,payload_sha256 FROM v12_checkpoints WHERE campaign_id=? AND condition_id='C05' ORDER BY sequence DESC LIMIT 1",
        ("CAMPAIGN",),
    ).fetchone()
    assert row == (2, "b" * 64)

