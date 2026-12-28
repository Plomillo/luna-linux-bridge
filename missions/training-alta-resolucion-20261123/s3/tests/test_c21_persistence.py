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
