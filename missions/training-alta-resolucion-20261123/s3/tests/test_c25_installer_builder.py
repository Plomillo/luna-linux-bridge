import hashlib,json,pathlib,subprocess,sys,tarfile
import pytest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"runtime"/"louksna-agent"))
from installer_builder import CanonicalPayloadBuilder
BRANCH="work/c05-v4-d15-control-repair-20261202"
def init_repo(root):
 root.mkdir();subprocess.run(["git","init","-q","-b",BRANCH,str(root)],check=True)
 subprocess.run(["git","-C",str(root),"config","user.email","t@example.invalid"],check=True)
 subprocess.run(["git","-C",str(root),"config","user.name","T"],check=True)
 (root/"runtime").mkdir();(root/"runtime"/"entry.py").write_text("print('luna')\n")
 subprocess.run(["git","-C",str(root),"add","runtime"],check=True);subprocess.run(["git","-C",str(root),"commit","-qm","fixture"],check=True)
def test_deb_and_shell_share_one_reproducible_payload(tmp_path):
 repo=tmp_path/"repo";init_repo(repo);out=tmp_path/"dist"
 b=CanonicalPayloadBuilder(repo,out,required_assets=["runtime/entry.py"],epoch=1700000000)
 r1=b.build(["runtime"]);archive_hash=hashlib.sha256((out/"payload.tar.gz").read_bytes()).hexdigest()
 r2=b.build(["runtime"])
 assert r1.payload_sha256==r2.payload_sha256==archive_hash
 assert (out/"LOUKSNA.deb").is_file() and (out/"LOUKSNA.sh").stat().st_mode&0o111
 text=(out/"LOUKSNA.sh").read_text()
 assert archive_hash in text and "__LOUKSNA_PAYLOAD__" in text
 with tarfile.open(out/"payload.tar.gz","r:gz") as tar:
  m=json.loads(tar.extractfile("CANONICAL_PAYLOAD_MANIFEST.json").read())
 assert m["source_branch"]==BRANCH and m["file_count"]==1
def test_builder_rejects_wrong_branch_and_private_key_payload(tmp_path):
 repo=tmp_path/"repo";init_repo(repo)
 builder=CanonicalPayloadBuilder(repo,tmp_path/"dist",required_assets=["runtime/entry.py"])
 subprocess.run(["git","-C",str(repo),"checkout","-b","forbidden"],check=True)
 with pytest.raises(RuntimeError,match="BRANCH_MISMATCH"):builder.build(["runtime"])
def test_payload_rejects_key_material(tmp_path):
 repo=tmp_path/"repo";init_repo(repo);(repo/"runtime"/"app.pem").write_text("-----BEGIN PRIVATE KEY-----\nfake\n")
 b=CanonicalPayloadBuilder(repo,tmp_path/"out",required_assets=["runtime/entry.py"])
 with pytest.raises(PermissionError,match="PRIVATE_KEY_FORBIDDEN"):b.build(["runtime"])
