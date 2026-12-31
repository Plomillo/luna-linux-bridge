#!/usr/bin/env python3
"""Create a read-only, hash-manifested evidence bundle for independent G23."""
from __future__ import annotations
import argparse,hashlib,json,os,shutil,sqlite3,subprocess,tarfile,sys
from pathlib import Path
from datetime import datetime,timezone

CAMPAIGN="LOUKSNA_METAGENTE_FIRST_20261123"
REQUIRED_CONDITIONS=[f"C{i:02d}" for i in range(1,27)]

def sha_file(p:Path)->str:
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
 return h.hexdigest()
def sha_bytes(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def jwrite(p:Path,obj):
 p.parent.mkdir(parents=True,exist_ok=True)
 p.write_text(json.dumps(obj,sort_keys=True,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
def copy_file(src:Path,dst:Path,required=True):
 if not src.is_file():
  if required:raise FileNotFoundError(str(src))
  return None
 dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
 return {"path":str(dst.relative_to(OUT)),"sha256":sha_file(dst),"bytes":dst.stat().st_size}
def copy_tree(src:Path,dst:Path,required=False):
 if not src.is_dir():
  if required:raise FileNotFoundError(str(src))
  return None
 if dst.exists():shutil.rmtree(dst)
 dst.parent.mkdir(parents=True,exist_ok=True);shutil.copytree(src,dst,symlinks=False)
 return {"path":str(dst.relative_to(OUT)),"file_count":sum(1 for x in dst.rglob('*') if x.is_file())}

def export_v12(db:Path,out:Path,candidate_sha:str,branch:str)->dict:
 c=sqlite3.connect(f"file:{db}?mode=ro",uri=True);c.row_factory=sqlite3.Row
 integrity=c.execute("PRAGMA integrity_check").fetchone()[0]
 conditions=[]
 for row in c.execute("SELECT * FROM v12_conditions WHERE campaign_id=? ORDER BY ordinal",(CAMPAIGN,)):
  d=dict(row)
  v=c.execute("SELECT * FROM v12_validations WHERE campaign_id=? AND condition_id=? ORDER BY created_at DESC,validation_id DESC LIMIT 1",(CAMPAIGN,d["condition_id"])).fetchone()
  cp=c.execute("SELECT * FROM v12_checkpoints WHERE campaign_id=? AND condition_id=? ORDER BY sequence DESC LIMIT 1",(CAMPAIGN,d["condition_id"])).fetchone()
  conditions.append({
   "condition_id":d.get("condition_id"),"ordinal":d.get("ordinal"),"title":d.get("title"),"state":d.get("state"),
   "section_sha256":d.get("section_sha256"),"acceptance_sha256":d.get("acceptance_sha256"),
   "executor_key":d.get("executor_key"),"validator_key":d.get("validator_key"),
   "latest_validation":dict(v) if v else None,
   "latest_checkpoint":({"sequence":cp["sequence"],"payload_sha256":cp["payload_sha256"],"payload":json.loads(cp["payload"])} if cp else None)
  })
 latest=c.execute("""WITH ranked AS (
 SELECT case_id,attempt_no,state,input_sha256,result_sha256,oracle_sha256,case_manifest_sha256,result_manifest_sha256,executor_id,created_at,
 ROW_NUMBER() OVER(PARTITION BY case_id ORDER BY attempt_no DESC,created_at DESC) rn
 FROM v12_attempts WHERE campaign_id=? AND condition_id='C05')
 SELECT * FROM ranked WHERE rn=1 ORDER BY case_id""",(CAMPAIGN,)).fetchall()
 case_rows=[dict(r) for r in latest]
 ids=[r["case_id"] for r in case_rows]
 case_hash=sha_bytes(("\n".join(ids)+"\n").encode())
 attempt_hash=sha_bytes(json.dumps(case_rows,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode())
 c05={
  "case_count":len(case_rows),"latest_pass_count":sum(r["state"]=="PASS" for r in case_rows),
  "input_hash_coverage":sum(bool(r["input_sha256"]) for r in case_rows),
  "result_hash_coverage":sum(bool(r["result_sha256"]) for r in case_rows),
  "oracle_hash_coverage":sum(bool(r["oracle_sha256"]) for r in case_rows),
  "case_manifest_hash_coverage":sum(bool(r["case_manifest_sha256"]) for r in case_rows),
  "result_manifest_hash_coverage":sum(bool(r["result_manifest_sha256"]) for r in case_rows),
  "case_ids_sha256":case_hash,"latest_attempt_rows_sha256":attempt_hash,
  "executor_ids":sorted(set(r["executor_id"] for r in case_rows if r["executor_id"]))
 }
 failures=[dict(r) for r in c.execute("SELECT failure_id,condition_id,classification,state,closure_attempt_id,closure_validation_sha256,created_at,closed_at FROM v12_failures WHERE campaign_id=? ORDER BY created_at",(CAMPAIGN,))]
 failure_counts={}
 for r in failures:failure_counts[r["state"]]=failure_counts.get(r["state"],0)+1
 tasks={}
 for label,p in [("C25",Path("/var/lib/custosz/reports/C25_INSTALLER_PARITY_VALIDATION.json")),("C26",Path("/var/lib/custosz/reports/C26_INDEPENDENT_RELEASE_VALIDATION.json"))]:
  if p.is_file():
   rep=json.loads(p.read_text())
   tid=rep.get("task_id")
   tr=c.execute("SELECT * FROM v12_tasks WHERE task_id=?",(tid,)).fetchone() if tid else None
   tasks[label]={"task_id":tid,"plan_id":rep.get("plan_id"),"task":dict(tr) if tr else None,"report_status":rep.get("status"),"report_source_commit":rep.get("source_commit")}
 result={
  "schema":"CUSTOSZ_V12_CAMPAIGN_EXPORT/1.0","campaign_id":CAMPAIGN,"candidate_sha":candidate_sha,"branch":branch,
  "database_integrity":integrity,"condition_count":len(conditions),
  "condition_pass_count":sum(x["state"]=="PASS" for x in conditions),
  "conditions":conditions,"c05_cases":c05,"failure_state_counts":failure_counts,
  "failure_count":len(failures),"failures":failures,"latest_c25_c26_tasks":tasks
 }
 jwrite(out,result);c.close()
 return result

def main():
 global OUT
 ap=argparse.ArgumentParser()
 ap.add_argument("--candidate-root",required=True,type=Path)
 ap.add_argument("--candidate-sha",required=True)
 ap.add_argument("--branch",required=True)
 ap.add_argument("--plan-protocol",required=True,type=Path)
 ap.add_argument("--c12-reference-chain",required=True,type=Path,
                 help="Hash-verifiable raw C12 Git commit-chain proof; historical refs are not required to be published.")
 ap.add_argument("--output-dir",required=True,type=Path)
 ap.add_argument("--db",default="/var/lib/custosz/custoszv12.sqlite3",type=Path)
 a=ap.parse_args();root=a.candidate_root.resolve();OUT=a.output_dir.resolve()
 actual=subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
 branch=a.branch
 if actual!=a.candidate_sha:raise SystemExit("CANDIDATE_SHA_MISMATCH:"+actual)
 ref="refs/heads/"+branch
 valid_ref=subprocess.run(["git","-C",str(root),"check-ref-format",ref],capture_output=True).returncode==0
 ancestor=subprocess.run(["git","-C",str(root),"merge-base","--is-ancestor",actual,ref],capture_output=True).returncode==0 if valid_ref else False
 if not ancestor:raise SystemExit("CANDIDATE_NOT_REACHABLE_FROM_REQUIRED_BRANCH:"+a.branch)
 if OUT.exists():shutil.rmtree(OUT)
 OUT.mkdir(parents=True)
 report_root=Path("/var/lib/custosz/reports");receipt_root=Path("/var/lib/custosz/receipts")
 source_root=Path("/home/diegoignacionorambuenamiranda/Luna-Workspace/GitHub/worktrees/c05-pr239-20261222").resolve()
 s3=source_root/"missions/training-alta-resolucion-20261123/s3"
 c25=json.loads((report_root/"C25_INSTALLER_PARITY_VALIDATION.json").read_text())
 c26=json.loads((report_root/"C26_INDEPENDENT_RELEASE_VALIDATION.json").read_text())
 if c25.get("status")!="PASS" or c26.get("status")!="PASS":raise SystemExit("C25_C26_REPORT_NOT_PASS")
 if c25.get("source_commit")!=actual or c26.get("source_commit")!=actual:raise SystemExit("C25_C26_SOURCE_COMMIT_MISMATCH")
 if c25.get("task_id") is None or c26.get("task_id") is None:raise SystemExit("C25_C26_TASK_ID_MISSING")
 # Durable V12 campaign and latest independent validation receipts.
 state=export_v12(a.db,OUT/"state/v12_campaign_export.json",actual,branch)
 if state["database_integrity"]!="ok":raise SystemExit("V12_DATABASE_INTEGRITY_NOT_OK")
 if state["condition_count"]!=26 or state["condition_pass_count"]!=26:raise SystemExit("C01_C26_NOT_ALL_PASS")
 if state["c05_cases"]["case_count"]!=1000 or state["c05_cases"]["latest_pass_count"]!=1000:raise SystemExit("C05_1000_CASES_NOT_ALL_PASS")
 if state["c05_cases"]["input_hash_coverage"]!=1000 or state["c05_cases"]["result_hash_coverage"]!=1000:raise SystemExit("C05_CASE_HASH_COVERAGE_INCOMPLETE")
 if state["c05_cases"]["case_manifest_hash_coverage"]!=1000 or state["c05_cases"]["result_manifest_hash_coverage"]!=1000:raise SystemExit("C05_MANIFEST_COVERAGE_INCOMPLETE")
 if state["latest_c25_c26_tasks"]["C25"]["task"]["state"]!="COMPLETED" or state["latest_c25_c26_tasks"]["C26"]["task"]["state"]!="COMPLETED":raise SystemExit("C25_C26_V12_TASK_NOT_COMPLETED")
 if state["latest_c25_c26_tasks"]["C25"]["report_source_commit"]!=actual or state["latest_c25_c26_tasks"]["C26"]["report_source_commit"]!=actual:raise SystemExit("C25_C26_TASK_PROVENANCE_MISMATCH")
 # Protocols and canonical authority bytes.
 copy_file(a.plan_protocol,OUT/"protocols/plan definitivo.txt")
 copy_file(root/"PROTODEFINITIVO.txt",OUT/"protocols/PROTODEFINITIVO.txt")
 authority=subprocess.check_output(["git","-C",str(root),"show",f"{actual}:Louksna.md"])
 (OUT/"protocols/Louksna.md").write_bytes(authority)
 # C05/C09 training population and independent audit.
 report_paths=[
  (report_root/"C05_GLOBAL_ACCEPTANCE_COMMIT_20261227.json","reports/C05_GLOBAL_ACCEPTANCE_COMMIT_20261227.json",True),
  (s3/"reports/C09_INDEPENDENT_VALIDATION.json","reports/C09_INDEPENDENT_VALIDATION.json",True),
  (s3/"reports/METAGENTE_LUNA_CERTIFICATION.json","reports/METAGENTE_LUNA_CERTIFICATION.json",True),
  (s3/"reports/C11_AGENT_INTEGRATION.json","reports/C11_AGENT_INTEGRATION.json",True),
  (s3/"reports/C12_REFERENCE_FREEZE.json","reports/C12_REFERENCE_FREEZE.json",True),
  (s3/"reports/C13_GUI_VALIDATION.json","reports/C13_GUI_VALIDATION.json",True),
  (s3/"reports/C14_SESSION_ORCHESTRATION_VALIDATION.json","reports/C14_SESSION_ORCHESTRATION_VALIDATION.json",True),
  (s3/"reports/C15_TOKENIZER_VALIDATION.json","reports/C15_TOKENIZER_VALIDATION.json",True),
  (report_root/"C16_GITHUB_API_VALIDATION.json","reports/C16_GITHUB_API_VALIDATION.json",True),
  (report_root/"C17_GIT_ENGINE_VALIDATION.json","reports/C17_GIT_ENGINE_VALIDATION.json",True),
  (report_root/"C18_WEBHOOKS_BRIDGE_VALIDATION.json","reports/C18_WEBHOOKS_BRIDGE_VALIDATION.json",True),
  (report_root/"C19_REMOTE_REASONING_VALIDATION.json","reports/C19_REMOTE_REASONING_VALIDATION.json",True),
  (report_root/"C20_VOICE_E2E_VALIDATION.json","reports/C20_VOICE_E2E_VALIDATION.json",True),
  (report_root/"C21_PERSISTENCE_CONTINUITY_VALIDATION.json","reports/C21_PERSISTENCE_CONTINUITY_VALIDATION.json",True),
  (report_root/"C22_APPROVAL_AUTONOMY_VALIDATION.json","reports/C22_APPROVAL_AUTONOMY_VALIDATION.json",True),
  (report_root/"C23_SECURITY_REPAIR_VALIDATION.json","reports/C23_SECURITY_REPAIR_VALIDATION.json",True),
  (report_root/"C24_INTEGRATED_AUDIT.json","reports/C24_INTEGRATED_AUDIT.json",True),
  (report_root/"C25_INSTALLER_PARITY_VALIDATION.json","reports/C25_INSTALLER_PARITY_VALIDATION.json",True),
  (report_root/"C26_INDEPENDENT_RELEASE_VALIDATION.json","reports/C26_INDEPENDENT_RELEASE_VALIDATION.json",True),
  (report_root/"C25_GIT_LFS_FAILURE_CLOSURE_20261230.json","repairs/C25_GIT_LFS_FAILURE_CLOSURE_20261230.json",True)
 ]
 for src,rel,req in report_paths:copy_file(src,OUT/rel,req)
 # C12 raw commit objects let a remote independent verifier prove historical baseline lineage
 # even where the old freeze candidate/tag refs were intentionally never published.
 copy_file(a.c12_reference_chain,OUT/"state/C12_REFERENCE_COMMIT_CHAIN.json",required=True)
 # Preserve the original C05 case snapshot referenced by C09.
 c09=json.loads((s3/"reports/C09_INDEPENDENT_VALIDATION.json").read_text())
 snap=c09.get("durable_snapshot",{})
 snap_rel=snap.get("path")
 if not snap_rel:raise SystemExit("C09_DURABLE_SNAPSHOT_PATH_MISSING")
 snap_src=(source_root/snap_rel).resolve()
 copy_file(snap_src,OUT/"cases/C09_CAMPAIGN_SNAPSHOT.sqlite3")
 # C25 exact source snapshot archive and exact build outputs.
 source_archive=c25.get("source_snapshot",{}).get("path")
 if not source_archive:raise SystemExit("C25_SOURCE_SNAPSHOT_ARCHIVE_PATH_MISSING")
 copy_file(Path(source_archive),OUT/"artifacts/C25_SOURCE_SNAPSHOT.tar.gz")
 dist=report_root/"dist"
 for n in ["LOUKSNA.deb","LOUKSNA.sh","payload.tar.gz","CANONICAL_PAYLOAD_MANIFEST.json"]:
  copy_file(dist/n,OUT/"artifacts"/n)
 # C26 original VM evidence and logs, keyed by the current task ID.
 evdir=Path(c26.get("evidence_dir",""))
 if not evdir.is_dir():raise SystemExit("C26_EVIDENCE_DIRECTORY_MISSING:"+str(evdir))
 copy_tree(evdir,OUT/"evidence/C26_CURRENT_TASK",required=True)
 # V12 receipts and raw condition evidence remain untouched and are copied byte-for-byte.
 copy_tree(receipt_root,OUT/"receipts",required=True)
 for condition in range(16,27):
  source_condition=Path("/var/lib/custosz/evidence")/f"C{condition:02d}"
  copy_tree(source_condition,OUT/"v12_evidence"/f"C{condition:02d}",required=False)
 # Recovery checkpoints and repair provenance.
 for src,rel in [
  (Path("/var/lib/custosz/checkpoints/C25_NO_CHECKOUT_REPAIR_20261230"),"repairs/C25_NO_CHECKOUT_REPAIR"),
  (Path("/var/lib/custosz/checkpoints/G23_C19_TEST_REPAIR_20261230"),"repairs/C19_TEST_REPAIR"),
  (Path("/var/lib/custosz/checkpoints/G23_DISK_RECOVERY_20261230"),"repairs/DISK_RECOVERY")
 ]:copy_tree(src,OUT/rel,required=False)
 # Capture model inventory by file metadata and hashes only; never load model weights.
 # A completed read-only home search on 2026-12-30 found no *.gguf files.
 # Model identity and local-model presence are taken from the C15/C19/C20 source reports;
 # do not rescan the user's full home tree or load model weights during certification.
 model_files=[]
 jwrite(OUT/"state/local_model_file_inventory.json",{"schema":"LOCAL_MODEL_FILE_INVENTORY/1.0",
  "inspection":"completed_read_only_home_search_2026-12-30_no_gguf_files_found; no model weights loaded",
  "files":model_files,"scope_note":"External/non-GGUF model locations are represented only by C15/C19/C20 original evidence."})
 # Current host measurements are observations only; they do not alter limits.
 mem={}
 for line in Path("/proc/meminfo").read_text().splitlines():
  if ":" in line:
   k,v=line.split(":",1);mem[k]=v.strip()
 sw=subprocess.run(["swapon","--show","--bytes"],capture_output=True,text=True).stdout
 cgroup={}
 for p in [Path("/sys/fs/cgroup/system.slice/custoszv12-c05-worker.service/memory.current"),Path("/sys/fs/cgroup/system.slice/custoszv12-c05-worker.service/memory.peak"),Path("/sys/fs/cgroup/system.slice/custoszv12-c05-worker.service/memory.swap.max")]:
  if p.exists():cgroup[p.name]=p.read_text().strip()
 jwrite(OUT/"state/host_resource_snapshot.json",{"schema":"HOST_RESOURCE_SNAPSHOT/1.0","captured_at_utc":datetime.now(timezone.utc).isoformat(),"meminfo":mem,"swapon_show_bytes":sw,"worker_cgroup":cgroup,"limits_modified":False})
 # Independent G14 release-scope and G15 hermeneutical non-regression evidence.
 scope_script=Path(__file__).with_name("louksna_g23_v2_scope_auditor.py")
 scope_cmd=[sys.executable,str(scope_script),"--candidate-root",str(root),
            "--evidence-root",str(OUT),"--candidate-sha",actual,
            "--authority",str(OUT/"protocols/Louksna.md")]
 scope_result=subprocess.run(scope_cmd,cwd=root,text=True,stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT,timeout=900)
 if scope_result.returncode!=0:
  raise SystemExit("G14_G15_SCOPE_AUDIT_FAILED:"+scope_result.stdout[-10000:])
 # The immutable input manifest excludes outputs that each independent G23/G24 run regenerates.
 # Those generated outputs remain in the tar, but are not misrepresented as original source evidence.
 derived_reports={
  "BUILD_MANIFEST.json","DEPENDENCY_MANIFEST.json","MODEL_MANIFEST.json","INSTALLATION_REPORT.json",
  "DEBIAN_13_TEST_REPORT.json","KDE_WAYLAND_TEST_REPORT.json","FUNCTIONAL_TEST_REPORT.json",
  "SMOKE_TEST_REPORT.json","CODE_QUALITY_REPORT.json","DEBUGGING_AND_REPAIR_REPORT.json",
  "ROOT_CAUSE_AND_REPAIR_LOG.json","NON_REGRESSION_REPORT.json","PAYLOAD_PARITY_REPORT.json",
  "METAGENTE_LUNA_INTEGRATION_REPORT.json","PIPER_CONFIGURATION_REPORT.json","PERSISTENT_TASKS_REPORT.json",
  "VOICE_CALL_CONTINUITY_REPORT.json","MULTI_SESSION_REPORT.json","TASK_QUEUE_REPORT.json",
  "TASK_STOP_RESUME_REPORT.json","RESOURCE_BUDGET_REPORT.json"}
 derived_root={"G23_EVIDENCE_VALIDATION.json","G23_VERDICT.json","G23_MATRIX.json","G23_LEDGER.json",
               "G23_REPORT.json","G23_ATTESTATION_VERIFICATION.json"}
 def immutable_input(rel):
  parts=Path(rel).parts
  if parts[0] in {"gate_evidence","revalidation"}:return False
  if rel in derived_root:return False
  if len(parts)>1 and parts[0]=="reports" and parts[-1] in derived_reports:return False
  return True
 all_entries=[];entries=[]
 for p in sorted(OUT.rglob("*")):
  if p.is_file() and p.name!="manifest.json":
   rel=str(p.relative_to(OUT))
   item={"path":rel,"bytes":p.stat().st_size,"sha256":sha_file(p)}
   all_entries.append(item)
   if immutable_input(rel):entries.append(item)
 external_names={"artifacts/LOUKSNA.deb","artifacts/LOUKSNA.sh","artifacts/payload.tar.gz"}
 external=[x for x in entries if x["path"] in external_names]
 if {x["path"] for x in external}!=external_names:raise SystemExit("RELEASE_ASSET_HASH_BINDINGS_MISSING")
 manifest={"schema":"LOUKSNA_G23_EVIDENCE_BUNDLE/1.0","candidate_sha":actual,"branch":branch,
  "campaign_id":CAMPAIGN,"generated_by":"CUSTOSZ_V12_EVIDENCE_EXPORT_WITH_IMMUTABLE_INPUT_MANIFEST",
  "manifest_scope":"IMMUTABLE_SOURCE_EVIDENCE_ONLY; generated gate evidence, validation/verdict, regression logs and wrapper reports are retained in the archive but regenerated by each independent run.",
  "file_count":len(entries),"total_bytes":sum(x["bytes"] for x in entries),"files":entries,
  "packaged_file_count":len(all_entries),"packaged_total_bytes":sum(x["bytes"] for x in all_entries),
  "generated_output_paths_excluded_from_input_manifest":[x["path"] for x in all_entries if x not in entries],
  "external_release_assets":external,
  "external_asset_delivery":"Three exact release assets are attached separately to the same immutable GitHub Release tag; G23/G24 download them into G23_EVIDENCE/artifacts before hash verification."}
 jwrite(OUT/"manifest.json",manifest)
 bundle=OUT.parent/"G23_EVIDENCE.tar.gz"
 omitted=external_names
 with tarfile.open(bundle,"w:gz",compresslevel=1) as tf:
  def exclude_external(info):
   if info.name.startswith("G23_EVIDENCE/") and info.name.split("G23_EVIDENCE/",1)[1] in omitted:return None
   return info
  tf.add(OUT,arcname="G23_EVIDENCE",filter=exclude_external)
 print(json.dumps({"candidate_sha":actual,"branch":branch,"condition_count":state["condition_count"],
  "c05_cases":state["c05_cases"],"input_file_count":manifest["file_count"],
  "packaged_file_count":manifest["packaged_file_count"],"input_bytes":manifest["total_bytes"],
  "bundle":str(bundle),"bundle_sha256":sha_file(bundle),"bundle_bytes":bundle.stat().st_size,
  "external_release_assets":external},sort_keys=True))
if __name__=="__main__":main()
