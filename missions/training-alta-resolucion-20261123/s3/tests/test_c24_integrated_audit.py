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
