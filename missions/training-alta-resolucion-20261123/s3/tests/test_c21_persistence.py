import hashlib,pathlib,sys
import pytest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"runtime"/"louksna-agent"))
from memory_store import MemoryStore,LAYERS
from attachment_store import AttachmentStore
def test_memory_15_layer_versioning_provenance_and_integrity(tmp_path):
 s=MemoryStore(tmp_path/"memory.sqlite3")
 r1=s.write(layer="L01",content={"x":1},source_id="chat-1",source_sha256="a"*64,record_id="r")
 r2=s.write(layer="L02",content={"x":2},source_id="task-1",source_sha256="b"*64,record_id="r")
 assert len(LAYERS)==15 and r2.version==2
 assert s.read("r")["content"]=={"x":2}
 assert [x["version"] for x in s.history("r")]==[1,2]
 assert s.verify_integrity()["status"]=="PASS"
def test_memory_isolates_session_scope_and_sensitive_writes_fail_closed(tmp_path):
 s=MemoryStore(tmp_path/"m.sqlite3")
 r=s.write(layer="L03",content={"private":"x"},source_id="session",source_sha256="c"*64,scope="SESSION_SHARED",session_id="s1")
 with pytest.raises(PermissionError):s.read(r.record_id,session_id="s2")
 with pytest.raises(RuntimeError,match="ENCRYPTION_KEY"):s.write(layer="L04",content={"secret":"x"},source_id="x",source_sha256="d"*64,sensitivity="SENSITIVE")
def test_attachment_content_addressed_scope_and_integrity(tmp_path):
 source=tmp_path/"input.txt";source.write_text("private attachment")
 store=AttachmentStore(tmp_path/"store")
 item=store.add(source,owner_scope="task-1",allow_root=tmp_path)
 got=store.get(item["attachment_id"],owner_scope="task-1")
 assert got["content"]==b"private attachment" and got["sha256"]==hashlib.sha256(got["content"]).hexdigest()
 with pytest.raises(KeyError):store.get(item["attachment_id"],owner_scope="task-2")
 assert item["automatic_publication"] is False
def test_attachment_rejects_symlink_and_outside_source(tmp_path):
 src=tmp_path/"x";src.write_text("x");link=tmp_path/"link";link.symlink_to(src)
 store=AttachmentStore(tmp_path/"store")
 with pytest.raises(ValueError):store.add(link,owner_scope="x")
 with pytest.raises(PermissionError):store.add(src,owner_scope="x",allow_root=tmp_path/"other")

def test_c21_executor_starts_fixture_condition_through_begin_condition():
    import sys
    runtime = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12"
    sys.path.insert(0, str(runtime))
    from c21_live_executor import _begin_c21_fixture_condition

    class ControllerSpy:
        def __init__(self):
            self.started = []

        def begin_condition(self, condition_id):
            self.started.append(condition_id)

        def set_state(self, *args, **kwargs):
            raise AssertionError("set_state does not transition conditions to IN_PROGRESS")

    controller = ControllerSpy()
    _begin_c21_fixture_condition(controller)
    assert controller.started == ["C21"]

def test_c21_outbox_reconciliation_joins_by_event_id_and_mission():
    import sqlite3
    import sys
    runtime = pathlib.Path(__file__).resolve().parents[1] / "runtime" / "custoszv12"
    sys.path.insert(0, str(runtime))
    from c21_live_executor import _count_mission_events_and_outbox

    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE v11_events(event_id INTEGER PRIMARY KEY, mission_id TEXT NOT NULL)")
    db.execute("CREATE TABLE v11_outbox(event_id INTEGER PRIMARY KEY, status TEXT NOT NULL)")
    db.executemany("INSERT INTO v11_events(event_id, mission_id) VALUES(?, ?)", [
        (1, "MISSION_A"), (2, "MISSION_A"), (3, "MISSION_B")
    ])
    db.executemany("INSERT INTO v11_outbox(event_id, status) VALUES(?, ?)", [
        (1, "PENDING"), (2, "DELIVERED"), (3, "PENDING")
    ])
    assert _count_mission_events_and_outbox(db, "MISSION_A") == (2, 2)
    assert _count_mission_events_and_outbox(db, "MISSION_B") == (1, 1)
    db.execute("DELETE FROM v11_outbox WHERE event_id=2")
    assert _count_mission_events_and_outbox(db, "MISSION_A") == (2, 1)

