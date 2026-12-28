import pathlib,sys,subprocess
import pytest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"runtime"/"louksna-agent"))
from git_database_api import GitDatabaseAPI
from git_engine import GitEngine,GitEngineError
SHA_A="a"*40; SHA_B="b"*40; SHA_C="c"*40
class Response:
 def __init__(self,data):self.data=data;self.status_code=200
 def json(self):return self.data
class FakeREST:
 def __init__(self):self.calls=[];self.ref_sha=SHA_A
 def get_repository(self,*a,**kw):self.calls.append(("repo",kw));return {"id":1391334801}
 def request(self,method,path,**kw):
  self.calls.append((method,path,kw))
  if method=="GET" and path.endswith("/git/ref/heads/main"):return Response({"ref":"refs/heads/main","object":{"sha":self.ref_sha}})
  if method=="GET" and "/git/commits/" in path:
   sha=path.rsplit("/",1)[1]
   return Response({"sha":sha,"tree":{"sha":SHA_B},"parents":[{"sha":SHA_A}] if sha==SHA_C else []})
  if method=="POST" and path.endswith("/git/trees"):return Response({"sha":SHA_B})
  if method=="POST" and path.endswith("/git/commits"):return Response({"sha":SHA_C})
  if method=="PATCH" and path.endswith("/git/refs/heads/main"):
   assert kw["json_body"]["force"] is False
   self.ref_sha=kw["json_body"]["sha"]
   return Response({"object":{"sha":self.ref_sha}})
  raise AssertionError((method,path,kw))

def test_git_db_publish_compares_ref_and_verifies_commit():
 rest=FakeREST();api=GitDatabaseAPI.__new__(GitDatabaseAPI);api.rest=rest;api.owner="Plomillo";api.repo="luna-linux-bridge"
 result=api.publish_tree(branch="main",expected_head=SHA_A,entries=[{"path":"x.txt","mode":"100644","type":"blob","sha":SHA_B}],message="test",operation_id="test")
 assert result["verified"] is True and result["commit_sha"]==SHA_C
 assert any(x[0]=="PATCH" and x[2]["json_body"]["force"] is False for x in rest.calls)

def test_git_db_rejects_concurrent_ref_change_before_mutation():
 rest=FakeREST();rest.ref_sha=SHA_B;api=GitDatabaseAPI.__new__(GitDatabaseAPI);api.rest=rest;api.owner="Plomillo";api.repo="repo"
 with pytest.raises(RuntimeError,match="GIT_REF_CONCURRENT_MODIFICATION"):
  api.update_ref("refs/heads/main",SHA_C,expected_old_sha=SHA_A,operation_id="race")
 assert not any(x[0]=="PATCH" for x in rest.calls)

def test_git_db_ref_update_uses_force_false_and_readback():
 rest=FakeREST();api=GitDatabaseAPI.__new__(GitDatabaseAPI);api.rest=rest;api.owner="Plomillo";api.repo="repo"
 out=api.update_ref("refs/heads/main",SHA_C,expected_old_sha=SHA_A,operation_id="id")
 assert out["object"]["sha"]==SHA_C
 assert rest.calls[-2][0]=="PATCH" and rest.calls[-2][2]["json_body"]["force"] is False

def test_git_database_rejects_unsafe_paths_and_invalid_sha():
 api=GitDatabaseAPI.__new__(GitDatabaseAPI);api.rest=FakeREST();api.owner="x";api.repo="y"
 with pytest.raises(ValueError):api.create_tree([{"path":"../escape","mode":"100644","type":"blob","sha":SHA_B}],base_tree=None,operation_id="x")
 with pytest.raises(ValueError):api.create_commit("bad","no-sha",[SHA_A],operation_id="x")

def test_git_engine_enforces_branch_and_forbidden_mutations(tmp_path):
 subprocess.run(["git","init","-q",str(tmp_path)],check=True)
 subprocess.run(["git","-C",str(tmp_path),"config","user.email","test@example.invalid"],check=True)
 subprocess.run(["git","-C",str(tmp_path),"config","user.name","Test"],check=True)
 (tmp_path/"f").write_text("x")
 subprocess.run(["git","-C",str(tmp_path),"add","f"],check=True)
 subprocess.run(["git","-C",str(tmp_path),"commit","-qm","initial"],check=True)
 branch=subprocess.check_output(["git","-C",str(tmp_path),"branch","--show-current"],text=True).strip()
 engine=GitEngine(tmp_path,allowed_branch=branch)
 assert engine.verify_repository()["fsck_status"]=="PASS"
 with pytest.raises(GitEngineError,match="NOT_PERMITTED"):engine.run(["reset","--hard"])
 with pytest.raises(GitEngineError,match="NOT_AUTHORIZED"):GitEngine(tmp_path,allowed_branch="unauthorized")
