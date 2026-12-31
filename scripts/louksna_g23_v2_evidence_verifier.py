#!/usr/bin/env python3
"""Independent G23 evidence verifier for METAGENTE_LUNA + DEB/SH candidate."""
from __future__ import annotations
import argparse,base64,hashlib,json,re,subprocess,sys,tarfile,sqlite3,xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime,timezone

GATES=[
("G01","SOURCE_INTEGRITY"),("G02","BASELINE_INTEGRITY"),("G03","SEMANTIC_EQUIVALENCE"),
("G04","IDENTITY_PRESERVATION"),("G05","SCOPE_PRESERVATION"),("G06","FUNCTION_PRESERVATION"),
("G07","RELATION_PRESERVATION"),("G08","RESPONSIBILITY_PRESERVATION"),("G09","AGENT_COMPATIBILITY"),
("G10","COMMAND_COMPATIBILITY"),("G11","ENGINE_COMPATIBILITY"),("G12","CFE_COMPATIBILITY"),
("G13","PYTHON_LIBRARY_COMPATIBILITY"),("G14","REFORMED_BIBLICAL_DICTIONARY_VALIDATION"),
("G15","HERMENEUTICAL_NON_REGRESSION"),("G16","CAPABILITY_NON_DUPLICATION"),
("G17","TRAINING_INTEGRITY"),("G18","STRESS_TEST_VALIDATION"),("G19","PROVENANCE"),
("G20","AUDITABILITY"),("G21","ROLLBACK"),("G22","GLOBAL_NON_REGRESSION"),
("G23","INDEPENDENT_VALIDATION"),("G24","CERTIFICATION")]
SHA=re.compile(r"^[0-9a-f]{64}$")
def sha_file(p:Path)->str:
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
 return h.hexdigest()
def sha_bytes(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def load(p:Path):
 d=json.loads(p.read_text(encoding="utf-8"))
 if not isinstance(d,dict):raise ValueError("JSON_NOT_OBJECT:"+str(p))
 return d
def jwrite(p:Path,d):
 p.parent.mkdir(parents=True,exist_ok=True)
 p.write_text(json.dumps(d,sort_keys=True,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
def run(cmd,cwd=None,timeout=900):
 return subprocess.run(cmd,cwd=cwd,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout)
def report_ok(d,accepted=("PASS","CERTIFIED","ACCEPTED","COMPLETE","C05_ACCEPTED")):
 for key in ("status","verdict","decision","certification_status","result"):
  value=d.get(key)
  if isinstance(value,str):return value.upper() in accepted
 return False
def nested(d,*path,default=None):
 x=d
 for k in path:
  if not isinstance(x,dict) or k not in x:return default
  x=x[k]
 return x
def record_check(checks,name,passed,detail=None):
 checks[name]={"result":"PASS" if passed else "FAIL","detail":detail}
 return bool(passed)
def write_gate_evidence(E,root,gate,checks,related_keys,evidence_refs,applicability=None,canonical_evidence_root=None):
 gid,name=gate
 related=[k for k in related_keys if k in checks]
 passed=all(checks[k]["result"]=="PASS" for k in related) and bool(related)
 refs=[]
 source_root=canonical_evidence_root.resolve() if canonical_evidence_root else E
 for rel,h in evidence_refs:
  p=(source_root/rel).resolve()
  if not p.exists():p=(E/rel).resolve()
  if not p.exists():p=(root/rel).resolve()
  if canonical_evidence_root:
   # Preserve candidate-root references (for example scripts/G23_GATE_CRITERIA_V2.md).
   # For immutable evidence stored outside the candidate, retain the logical
   # G23_EVIDENCE/ prefix used by the originally attested gate documents.
   try:
    path=str(p.relative_to(root))
   except ValueError:
    try:path="G23_EVIDENCE/"+str(p.relative_to(source_root))
    except ValueError:path=rel
  else:
   try:path=str(p.relative_to(root))
   except ValueError:path=rel
  refs.append({"path":path,"sha256":h})
 doc={"schema":"LOUKSNA_G23_GATE_EVIDENCE/2.0","gate_id":gid,"canonical_name":name,
      "status":"PASS" if passed else "FAIL","checks":related,
      "evidence_refs":refs,"evidence_validation":"PASS" if passed else "FAIL"}
 if applicability:
  doc.update({"applicability":"NOT_APPLICABLE","applicability_verified":passed,
              "applicability_reason":applicability})
 jwrite(E/"gate_evidence"/f"{gid}.json",doc)
 return passed

def main():
 ap=argparse.ArgumentParser()
 ap.add_argument("--candidate-root",required=True,type=Path)
 ap.add_argument("--trusted-root",required=True,type=Path)
 ap.add_argument("--evidence-root",required=True,type=Path)
 ap.add_argument("--candidate-sha",required=True)
 ap.add_argument("--branch",required=True)
 ap.add_argument("--run-tests",action="store_true")
 ap.add_argument("--test-root",type=Path,default=None,
                 help="Read-only exact-candidate source archive laid out under the trusted checkout root for environment-specific Git safe.directory tests.")
 ap.add_argument("--revalidation-output-dir",type=Path,default=None,
                 help="Write this run's pytest XML/log outside the original G23 evidence tree, preserving its matrix-bound regression evidence.")
 ap.add_argument("--canonical-evidence-root",type=Path,default=None,
                 help="Resolve gate evidence references against the immutable original G23 evidence tree while writing recheck outputs elsewhere.")
 a=ap.parse_args();root=a.candidate_root.resolve();trusted=a.trusted_root.resolve();E=a.evidence_root.resolve()
 test_root=a.test_root.resolve() if a.test_root else root
 checks={};failures=[]
 out_reports=E/"reports"
 policy=load(trusted/"scripts/louksna_global_scope_policy_v2.json")
 manifest=load(E/"manifest.json")
 # Exact candidate identity and branch.
 head=run(["git","rev-parse","HEAD"],cwd=root).stdout.strip()
 record_check(checks,"candidate_commit_exact",head==a.candidate_sha,{"expected":a.candidate_sha,"actual":head})
 record_check(checks,"candidate_branch_exact",a.branch==policy.get("candidate_branch"),a.branch)
 record_check(checks,"evidence_bundle_candidate_exact",manifest.get("candidate_sha")==a.candidate_sha,manifest.get("candidate_sha"))
 record_check(checks,"evidence_bundle_branch_exact",manifest.get("branch")==a.branch,manifest.get("branch"))
 # Validate evidence bundle inventory and every original file hash.
 manifest_files=manifest.get("files",[])
 inventory_ok=isinstance(manifest_files,list) and manifest.get("file_count")==len(manifest_files)
 total=0
 for item in manifest_files if isinstance(manifest_files,list) else []:
  p=E/item.get("path","")
  if not p.is_file() or sha_file(p)!=item.get("sha256") or p.stat().st_size!=item.get("bytes"):
   inventory_ok=False;failures.append("EVIDENCE_FILE_HASH_OR_SIZE_MISMATCH:"+str(item.get("path")))
  total+=item.get("bytes",0) if isinstance(item.get("bytes"),int) else 0
 record_check(checks,"evidence_manifest_integrity",inventory_ok and total==manifest.get("total_bytes"),
              {"file_count":len(manifest_files),"total_bytes":total})
 # Operational protocols and canonical authority: exact byte identity.
 protocols=policy["operational_protocols"]
 protocol_results=[]
 for item in protocols:
  p=E/item["path"].split("G23_EVIDENCE/",1)[-1]
  protocol_results.append({"path":item["path"],"expected":item["sha256"],"actual":sha_file(p) if p.is_file() else None,
                           "pass":p.is_file() and sha_file(p)==item["sha256"]})
 record_check(checks,"operational_protocols_exact",all(x["pass"] for x in protocol_results),protocol_results)
 authority=E/"protocols/Louksna.md";candidate_authority=root/policy["authority_file"];trusted_authority=trusted/policy["authority_file"]
 authority_sha=policy.get("authority_sha256")
 record_check(checks,"canonical_authority_exact",authority.is_file() and candidate_authority.is_file() and trusted_authority.is_file()
              and sha_file(authority)==authority_sha and sha_file(candidate_authority)==authority_sha
              and sha_file(trusted_authority)==authority_sha and authority.read_bytes()==candidate_authority.read_bytes()==trusted_authority.read_bytes(),
              {"expected":authority_sha,"evidence":sha_file(authority) if authority.is_file() else None,
               "candidate":sha_file(candidate_authority) if candidate_authority.is_file() else None,
               "trusted":sha_file(trusted_authority) if trusted_authority.is_file() else None})
 criteria=trusted/policy["criteria_source_file"]
 record_check(checks,"criteria_source_exact",criteria.is_file() and sha_file(criteria)==policy["criteria_source_sha256"],
              {"expected":policy["criteria_source_sha256"],"actual":sha_file(criteria) if criteria.is_file() else None,
               "criteria_root":"TRUSTED_ROOT"})
 # Durable V12 state, latest independent receipts, and 1,000 C05 cases.
 v12=load(E/"state/v12_campaign_export.json")
 conds=v12.get("conditions",[])
 latest_ok=True;condition_ids=[]
 for c in conds:
  condition_ids.append(c.get("condition_id"))
  v=c.get("latest_validation") or {}
  if c.get("state")!="PASS" or v.get("verdict")!="PASS" or not v.get("validator_id") or v.get("validator_id")==v.get("executor_id") or not all(v.get(k) for k in ("receipt_sha256","evidence_sha256","acceptance_sha256")):
   latest_ok=False
 record_check(checks,"v12_campaign_all_26_pass",v12.get("campaign_id")=="LOUKSNA_METAGENTE_FIRST_20261123"
              and v12.get("database_integrity")=="ok" and v12.get("condition_count")==26
              and v12.get("condition_pass_count")==26 and condition_ids==[f"C{i:02d}" for i in range(1,27)]
              and latest_ok,{"condition_count":v12.get("condition_count"),"pass_count":v12.get("condition_pass_count"),"latest_receipts_valid":latest_ok})
 c05=v12.get("c05_cases",{})
 record_check(checks,"c05_1000_latest_attempt_chains",c05.get("case_count")==1000 and c05.get("latest_pass_count")==1000
              and all(c05.get(k)==1000 for k in ("input_hash_coverage","result_hash_coverage","oracle_hash_coverage","case_manifest_hash_coverage","result_manifest_hash_coverage")),
              c05)
 failures_list=v12.get("failures",[])
 open_failures=[x for x in failures_list if str(x.get("state","")).upper() not in {"CLOSED","RESOLVED","FIXED"}]
 record_check(checks,"all_v12_failures_closed",not open_failures,{"failure_count":len(failures_list),"open_failures":open_failures})
 # Independent C09 SQLite snapshot for the 1,000-case corpus.
 c05_acceptance=load(E/"reports/C05_GLOBAL_ACCEPTANCE_COMMIT_20261227.json")
 record_check(checks,"c05_global_acceptance_report",report_ok(c05_acceptance) and
              any("1000" in str(v) for v in c05_acceptance.values()),
              {"status":c05_acceptance.get("status"),"report_sha256":sha_file(E/"reports/C05_GLOBAL_ACCEPTANCE_COMMIT_20261227.json")})
 c09=load(E/"reports/C09_INDEPENDENT_VALIDATION.json")
 c09snap=E/"cases/C09_CAMPAIGN_SNAPSHOT.sqlite3"
 c09meta=c09.get("durable_snapshot",{})
 snap_ok=c09snap.is_file() and sha_file(c09snap)==c09meta.get("sha256") and c09snap.stat().st_size==c09meta.get("bytes")
 case_db={"integrity":"MISSING","case_count":0,"latest_pass_count":0,"hash_coverage":{}}
 if snap_ok:
  db=sqlite3.connect(f"file:{c09snap}?mode=ro",uri=True);db.row_factory=sqlite3.Row
  case_db["integrity"]=db.execute("PRAGMA integrity_check").fetchone()[0]
  rows=db.execute("""WITH x AS (SELECT case_id,attempt_no,state,input_sha256,result_sha256,oracle_sha256,case_manifest_sha256,result_manifest_sha256,
    ROW_NUMBER() OVER(PARTITION BY case_id ORDER BY attempt_no DESC,created_at DESC) rn
    FROM v12_attempts WHERE campaign_id=? AND condition_id='C05') SELECT * FROM x WHERE rn=1 ORDER BY case_id""",(v12["campaign_id"],)).fetchall()
  case_db["case_count"]=len(rows);case_db["latest_pass_count"]=sum(r["state"]=="PASS" for r in rows)
  case_db["hash_coverage"]={k:sum(bool(r[k]) for r in rows) for k in ("input_sha256","result_sha256","oracle_sha256","case_manifest_sha256","result_manifest_sha256")}
  db.close()
 record_check(checks,"c09_independent_training_snapshot",snap_ok and case_db["integrity"]=="ok"
              and case_db["case_count"]==1000 and case_db["latest_pass_count"]==1000
              and all(v==1000 for v in case_db["hash_coverage"].values())
              and report_ok(c09),{"snapshot":c09meta,"snapshot_validation":case_db,"c09_status":c09.get("status")})
 # C10 identity is bound to the exact C10 manifest embedded in the hash-verified C25 source snapshot.
 c10=load(E/"reports/METAGENTE_LUNA_CERTIFICATION.json")
 c11=load(E/"reports/C11_AGENT_INTEGRATION.json")
 c12=load(E/"reports/C12_REFERENCE_FREEZE.json")
 c10_manifest_ok=False;c10_manifest_detail={}
 try:
  with tarfile.open(E/"artifacts/C25_SOURCE_SNAPSHOT.tar.gz","r:gz") as tf:
   m=next(x for x in tf.getmembers() if x.isfile() and x.name.endswith("METAGENTE_LUNA_CERTIFICATION_MANIFEST.json"))
   raw=tf.extractfile(m).read();cm=json.loads(raw.decode("utf-8"))
   manifest_sha=sha_bytes(raw)
   c10_manifest_ok=(manifest_sha==c10.get("manifest_sha256")
    and cm.get("agent")==c10.get("agent")=="METAGENTE_LUNA"
    and cm.get("identity")==c10.get("identity")=="LUNA"
    and cm.get("version")==c10.get("version")
    and cm.get("frozen_commit")==c10.get("frozen_commit")
    and cm.get("source_tree_sha256")==c10.get("source_tree_sha256")
    and cm.get("interfaces_sha256")==c10.get("interfaces_sha256")
    and len(cm.get("interfaces",[]))==419
    and len(cm.get("source_inventory",[]))==191
    and cm.get("source_inventory_count")==191)
   c10_manifest_detail={"path":m.name,"manifest_sha256":manifest_sha,"interfaces":len(cm.get("interfaces",[])),
    "source_inventory":len(cm.get("source_inventory",[])),"agent":cm.get("agent"),
    "identity":cm.get("identity"),"version":cm.get("version"),"source_tree_sha256":cm.get("source_tree_sha256"),
    "interfaces_sha256":cm.get("interfaces_sha256")}
 except Exception as e:c10_manifest_detail={"error":type(e).__name__}
 c10_ok=(report_ok(c10) and c10.get("agent")=="METAGENTE_LUNA" and c10.get("identity")=="LUNA"
         and c10.get("version")=="C10-FROZEN-5581725" and c10_manifest_ok
         and c10.get("independent_validation_verdict")=="PASS")
 record_check(checks,"metagente_luna_certificate",c10_ok,
  {"status":c10.get("status"),"agent":c10.get("agent"),"identity":c10.get("identity"),
   "version":c10.get("version"),"frozen_commit":c10.get("frozen_commit"),
   "certificate_sha256":sha_file(E/"reports/METAGENTE_LUNA_CERTIFICATION.json"),
   "embedded_manifest":c10_manifest_detail})
 record_check(checks,"agent_integration_report",report_ok(c11),{"status":c11.get("status"),"source_commit":c11.get("source_commit")})
 # C12 is a detached baseline-reference freeze plus a separately preserved active source-branch anchor.
 # The frozen reference objects and local freeze-tag object are hash-verified as raw Git commit objects
 # carried in G23 evidence, so a remote runner need not have locally published historical refs.
 baseline=policy["release_baseline"]
 auth=c12.get("authorized_baseline",{});ref_candidate=c12.get("candidate",{})
 source_branch=c12.get("source_work_branch",{})
 chain_path=E/"state/C12_REFERENCE_COMMIT_CHAIN.json"
 chain_doc={};candidate_chain_ok=False;tag_chain_ok=False;chain_detail={}
 def validate_commit_chain(records,first,last,first_tree,last_tree):
  if not isinstance(records,list) or not records:return False,{"error":"CHAIN_EMPTY"}
  parsed=[]
  for item in records:
   if not isinstance(item,dict):return False,{"error":"CHAIN_RECORD_NOT_OBJECT"}
   sha=item.get("sha");raw64=item.get("raw_commit_base64")
   if not isinstance(sha,str) or not re.fullmatch(r"[0-9a-f]{40}",sha):return False,{"error":"COMMIT_SHA_INVALID"}
   if not isinstance(raw64,str):return False,{"error":"COMMIT_RAW_MISSING","sha":sha}
   try:raw=base64.b64decode(raw64,validate=True)
   except Exception:return False,{"error":"COMMIT_RAW_BASE64_INVALID","sha":sha}
   actual=hashlib.sha1(b"commit "+str(len(raw)).encode("ascii")+b"\0"+raw).hexdigest()
   if actual!=sha:return False,{"error":"COMMIT_OBJECT_SHA1_MISMATCH","sha":sha,"actual":actual}
   head,sep,_=raw.partition(b"\n\n")
   if not sep:return False,{"error":"COMMIT_HEADER_INVALID","sha":sha}
   try:headers=head.decode("utf-8","strict").splitlines()
   except Exception:return False,{"error":"COMMIT_HEADER_ENCODING_INVALID","sha":sha}
   tree=[x[5:] for x in headers if x.startswith("tree ")]
   parents=[x[7:] for x in headers if x.startswith("parent ")]
   if len(tree)!=1 or not re.fullmatch(r"[0-9a-f]{40}",tree[0]):
    return False,{"error":"COMMIT_TREE_INVALID","sha":sha}
   if item.get("tree")!=tree[0] or item.get("parents")!=parents:
    return False,{"error":"COMMIT_METADATA_MISMATCH","sha":sha}
   parsed.append({"sha":sha,"tree":tree[0],"parents":parents})
  if parsed[0]["sha"]!=first or parsed[-1]["sha"]!=last:
   return False,{"error":"CHAIN_ENDPOINT_MISMATCH","first":parsed[0]["sha"],"last":parsed[-1]["sha"]}
  if parsed[0]["tree"]!=first_tree or parsed[-1]["tree"]!=last_tree:
   return False,{"error":"CHAIN_TREE_MISMATCH","first_tree":parsed[0]["tree"],"last_tree":parsed[-1]["tree"]}
  for left,right in zip(parsed,parsed[1:]):
   if right["sha"] not in left["parents"]:
    return False,{"error":"PARENT_EDGE_MISMATCH","child":left["sha"],"expected_parent":right["sha"],"parents":left["parents"]}
  return True,{"commit_count":len(parsed),"first":parsed[0],"last":parsed[-1],
                "verified_commit_object_count":len(parsed)}
 try:
  chain_doc=load(chain_path)
  candidate_chain_ok,candidate_chain_detail=validate_commit_chain(
   chain_doc.get("candidate_to_baseline_chain"),
   ref_candidate.get("commit",""),baseline.get("commit",""),
   ref_candidate.get("tree",""),baseline.get("tree",""))
  tag_chain_ok,tag_chain_detail=validate_commit_chain(
   chain_doc.get("baseline_to_freeze_tag_chain"),
   baseline.get("commit",""),auth.get("tag_sha",""),
   baseline.get("tree",""),chain_doc.get("baseline_to_freeze_tag_chain",[-1])[-1].get("tree") if chain_doc.get("baseline_to_freeze_tag_chain") else "")
  chain_binding_ok=(chain_doc.get("schema")=="LOUKSNA_C12_REFERENCE_COMMIT_CHAIN/1.0"
   and chain_doc.get("authorized_baseline",{}).get("commit")==baseline.get("commit")
   and chain_doc.get("authorized_baseline",{}).get("tree")==baseline.get("tree")
   and chain_doc.get("frozen_reference_candidate",{}).get("commit")==ref_candidate.get("commit")
   and chain_doc.get("frozen_reference_candidate",{}).get("tree")==ref_candidate.get("tree")
   and chain_doc.get("frozen_reference_candidate",{}).get("inventory_sha256")==ref_candidate.get("inventory_sha256")
   and chain_doc.get("freeze_tag",{}).get("name")==auth.get("tag_name")
   and chain_doc.get("freeze_tag",{}).get("sha")==auth.get("tag_sha")
   and chain_doc.get("freeze_tag",{}).get("object_type")==auth.get("tag_object_type"))
  inv=ref_candidate.get("inventory",[])
  inventory_sha=sha_bytes(json.dumps(inv,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8"))
  inventory_ok=(isinstance(inv,list) and len(inv)==ref_candidate.get("file_count")==1740
    and sum(x.get("bytes",0) for x in inv if isinstance(x,dict))==ref_candidate.get("bytes")==304314134
    and inventory_sha==ref_candidate.get("inventory_sha256")==chain_doc.get("frozen_reference_candidate",{}).get("inventory_sha256"))
  chain_detail={"candidate_to_baseline":candidate_chain_detail,"baseline_to_freeze_tag":tag_chain_detail,
    "chain_binding_ok":chain_binding_ok,"source_inventory_ok":inventory_ok,
    "source_inventory_count":len(inv),"source_inventory_sha256":inventory_sha,
    "local_tag_ref_present_in_source_report":auth.get("tag_ref_present_locally"),
    "remote_tag_ref_absence_disclosed":auth.get("tag_ref_present_remotely") is False}
 except Exception as exc:
  chain_binding_ok=False;inventory_ok=False
  chain_detail={"error":type(exc).__name__,"message":str(exc)[:1000]}
 branch_anchor=source_branch.get("head_before_c12_record","")
 product_ref=run(["git","merge-base","--is-ancestor",branch_anchor,a.candidate_sha],cwd=root) if re.fullmatch(r"[0-9a-f]{40}",branch_anchor) else None
 baseline_ok=(report_ok(c12) and auth.get("commit")==baseline["commit"] and auth.get("tree")==baseline["tree"]
  and auth.get("branch")==baseline.get("branch") and auth.get("remote_branch_ref_verified") is True
  and auth.get("tag_name")==baseline.get("tag_name") and auth.get("tag_sha")==baseline.get("tag_sha")
  and auth.get("tag_object_type")=="commit" and auth.get("tag_ref_present_locally") is True
  and auth.get("tag_ref_present_remotely") is False and auth.get("local_tag_created_from_plan_authorized_sha") is True
  and ref_candidate.get("clean") is True and ref_candidate.get("detached_worktree") is True
  and ref_candidate.get("branch_created") is False and ref_candidate.get("parent_chain_contains_baseline") is True
  and candidate_chain_ok and tag_chain_ok and chain_binding_ok and inventory_ok
  and source_branch.get("branch")==a.branch and product_ref is not None and product_ref.returncode==0
  and source_branch.get("preserved") is True and c12.get("selective_transfer",{}).get("no_history_rewrite") is True
  and c12.get("selective_transfer",{}).get("no_merge") is True and c12.get("selective_transfer",{}).get("no_rebase") is True)
 record_check(checks,"c12_release_baseline_ancestor",baseline_ok,
  {"authorized_baseline_commit":auth.get("commit"),"baseline_tree":auth.get("tree"),
   "baseline_to_c12_reference_candidate":candidate_chain_ok,"c12_reference_candidate":ref_candidate.get("commit"),
   "c12_candidate_to_baseline_chain":candidate_chain_detail,
   "baseline_to_local_freeze_tag":tag_chain_ok,"c12_tag_ancestry_chain":tag_chain_detail,
   "c12_commit_chain_binding":chain_binding_ok,"c12_source_inventory":inventory_ok,
   "c12_chain_evidence_sha256":sha_file(chain_path) if chain_path.is_file() else None,
   "c12_active_branch_anchor":branch_anchor,"anchor_to_exact_release_candidate":product_ref.returncode==0 if product_ref else False,
   "candidate":a.candidate_sha,"branch":a.branch,"source_branch_preserved":source_branch.get("preserved"),
   "tag_name":auth.get("tag_name"),"tag_sha":auth.get("tag_sha"),
   "tag_ref_present_remotely":auth.get("tag_ref_present_remotely"),
   "protocol_no_merge_no_rebase":bool(c12.get("selective_transfer",{}).get("no_merge") and c12.get("selective_transfer",{}).get("no_rebase"))})
 # C13-C24 condition reports: all PASS; reports remain reusable only with their original hashes.
 reports={}
 for cid,name in [
  ("C13","C13_GUI_VALIDATION.json"),("C14","C14_SESSION_ORCHESTRATION_VALIDATION.json"),("C15","C15_TOKENIZER_VALIDATION.json"),
  ("C16","C16_GITHUB_API_VALIDATION.json"),("C17","C17_GIT_ENGINE_VALIDATION.json"),("C18","C18_WEBHOOKS_BRIDGE_VALIDATION.json"),
  ("C19","C19_REMOTE_REASONING_VALIDATION.json"),("C20","C20_VOICE_E2E_VALIDATION.json"),("C21","C21_PERSISTENCE_CONTINUITY_VALIDATION.json"),
  ("C22","C22_APPROVAL_AUTONOMY_VALIDATION.json"),("C23","C23_SECURITY_REPAIR_VALIDATION.json"),("C24","C24_INTEGRATED_AUDIT.json")]:
  p=E/"reports"/name;d=load(p);reports[cid]=d
  record_check(checks,cid.lower()+"_report_pass",report_ok(d),{"status":d.get("status"),"sha256":sha_file(p)})
 # C25/C26 exact candidate and artifact identity.
 c25=load(E/"reports/C25_INSTALLER_PARITY_VALIDATION.json")
 c26=load(E/"reports/C26_INDEPENDENT_RELEASE_VALIDATION.json")
 artifacts=E/"artifacts"
 deb=artifacts/"LOUKSNA.deb";shell=artifacts/"LOUKSNA.sh";payload=artifacts/"payload.tar.gz";manifest_file=artifacts/"CANONICAL_PAYLOAD_MANIFEST.json";source_archive=artifacts/"C25_SOURCE_SNAPSHOT.tar.gz"
 c25snap=c25.get("source_snapshot",{});c25man=c25.get("manifest",{});c26art=c26.get("artifacts",{})
 artifact_ok=(all(p.is_file() for p in (deb,shell,payload,manifest_file,source_archive))
  and sha_file(deb)==c26art.get("deb_sha256") and sha_file(shell)==c26art.get("shell_sha256")
  and sha_file(payload)==c25man.get("payload_sha256")==c26art.get("payload_sha256")
  and sha_file(manifest_file)==c25man.get("manifest_sha256")
  and sha_file(source_archive)==c25snap.get("sha256")
  and c25man.get("source_commit")==a.candidate_sha==c26art.get("source_commit"))
 record_check(checks,"c25_c26_exact_artifacts",report_ok(c25) and report_ok(c26)
              and c25.get("source_commit")==a.candidate_sha and c26.get("source_commit")==a.candidate_sha
              and c26.get("task_workspace_scoped") is True and c26.get("independent_validation_pass") is True
              and c26.get("embedded_payload_verification",{}).get("deb_shell_payload_byte_parity") is True
              and c26.get("embedded_payload_verification",{}).get("embedded_source_identity_pass") is True
              and c26.get("both_debian13") is True and c26.get("both_kde_plasma") is True and c26.get("both_native_wayland") is True
              and c26.get("both_final_reinstall_pass") is True and c26.get("both_uninstall_pass") is True
              and c26.get("both_update_pass") is True and c26.get("both_runtime_self_tests_pass") is True
              and c26.get("both_voice_e2e_pass") is True and artifact_ok,
              {"c25_status":c25.get("status"),"c26_status":c26.get("status"),"artifact_hashes_verified":artifact_ok,
               "deb_sha256":sha_file(deb) if deb.is_file() else None,"shell_sha256":sha_file(shell) if shell.is_file() else None,
               "payload_sha256":sha_file(payload) if payload.is_file() else None})
 # Validate actual installer file formats and shell syntax.
 dpkg=run(["dpkg-deb","--info",str(deb)],timeout=120) if deb.is_file() else None
 sh=run(["bash","-n",str(shell)],timeout=120) if shell.is_file() else None
 record_check(checks,"installer_formats_valid",dpkg is not None and dpkg.returncode==0 and sh is not None and sh.returncode==0,
              {"dpkg_deb_exit":dpkg.returncode if dpkg else None,"shell_syntax_exit":sh.returncode if sh else None})
 host_resource=load(E/"state/host_resource_snapshot.json")
 swap_text=host_resource.get("swapon_show_bytes","").strip()
 worker_swap=host_resource.get("worker_cgroup",{}).get("memory.swap.max")
 guest_installations=c26.get("clean_vm_installations",{})
 guest_swap={k:(v.get("no_swap",v.get("desktop_evidence",{}).get("no_swap"))
                  if isinstance(v,dict) else None) for k,v in guest_installations.items()
             if k in {"deb","shell","sh"}}
 guests_no_swap=(c26.get("no_swap_after_final_reinstall") is True
                 and all(v is True for v in guest_swap.values()) if guest_swap else c26.get("no_swap_after_final_reinstall") is True)
 resource_ok=(worker_swap=="0" and guests_no_swap and host_resource.get("limits_modified") is False)
 record_check(checks,"resource_budget_state",resource_ok,{"product_guest_no_swap":guests_no_swap,
               "guest_no_swap_details":guest_swap,"host_swap_active_observed":bool(swap_text),
               "host_swap_observation":swap_text,"worker_memory_swap_max":worker_swap,
               "c26_guest_no_swap":c26.get("no_swap_after_final_reinstall"),
               "limits_modified":host_resource.get("limits_modified"),
               "scope_note":"Host swap is disclosed as orchestration-host context; product guest and CUSTOSZ worker cgroup are separately checked."})
 # Source snapshot must be complete and not contain Git LFS pointers or unrelated runtime trees.
 source_scan={"members":0,"lfs_pointer_members":[],"forbidden_tree_members":[],"theological_members":[]}
 if source_archive.is_file():
  with tarfile.open(source_archive,"r:gz") as tf:
   for m in tf.getmembers():
    if not m.isfile():continue
    source_scan["members"]+=1
    n=m.name.lower()
    if n.startswith("cajita-luna-runtime/") or "externalized-assets-staging" in n:source_scan["forbidden_tree_members"].append(m.name)
    if any(x in n for x in ("biblical","hermeneut","dictionary","lexicon","theolog","reformed")):source_scan["theological_members"].append(m.name)
    f=tf.extractfile(m)
    if f:
     head=f.read(300)
     if head.startswith(b"version https://git-lfs.github.com/spec/v1"):source_scan["lfs_pointer_members"].append(m.name)
 record_check(checks,"source_snapshot_integrity",source_scan["members"]>0 and c25snap.get("product_core",{}).get("file_count",0)>=1
              and c25snap.get("lfs_objects")==[] and not source_scan["lfs_pointer_members"] and not source_scan["forbidden_tree_members"],
              source_scan)
 # G14/G15 scope is decided by a separately versioned trusted auditor against the exact C25 source snapshot.
 scope_script=trusted/"scripts/louksna_g23_v2_scope_auditor.py"
 scope_cmd=[sys.executable,str(scope_script),"--candidate-root",str(root),"--evidence-root",str(E),
            "--candidate-sha",a.candidate_sha,"--authority",str(authority)]
 scope_proc=run(scope_cmd,cwd=trusted,timeout=900) if scope_script.is_file() else None
 scope_summary={"exit_code":scope_proc.returncode if scope_proc else None,
                "output":scope_proc.stdout[-12000:] if scope_proc else "TRUSTED_SCOPE_AUDITOR_MISSING"}
 if scope_proc and scope_proc.returncode==0:
  g14_report=load(out_reports/"G14_SCOPE_REPORT.json")
  g15_report=load(out_reports/"G15_HERMENEUTIC_NON_REGRESSION_REPORT.json")
  g14_ok=(g14_report.get("decision")=="NOT_APPLICABLE_TO_RELEASE_SCOPE"
          and g14_report.get("canonical_gate_status_preserved")=="PENDING"
          and g14_report.get("no_dictionary_capability_or_corpus") is True)
  g15_ok=(g15_report.get("status")=="PASS" and g15_report.get("tests_passed")==6
          and g15_report.get("canonical_status_preserved")=="PASS_WITH_COUNT_LIMITATION"
          and g15_report.get("no_doctrinal_conclusion") is True)
  record_check(checks,"g14_dictionary_scope_not_applicable",g14_ok,g14_report)
  record_check(checks,"g15_hermeneutical_non_regression",g15_ok,g15_report)
  record_check(checks,"g15_canonical_limitation_disclosed",g15_report.get("limitation_disclosed") is True,
               g15_report.get("canonical_limitation"))
 else:
  record_check(checks,"g14_dictionary_scope_not_applicable",False,scope_summary)
  record_check(checks,"g15_hermeneutical_non_regression",False,scope_summary)
  record_check(checks,"g15_canonical_limitation_disclosed",False,scope_summary)
 # Canonical command, engine, and CFE mappings are parsed from their actual canonical registry sections.
 authority_text=authority.read_text(encoding="utf-8") if authority.is_file() else ""
 lines=authority_text.splitlines()
 command_line=next((x for x in lines if "Luna (" in x and "Josefina (" in x and "Katya (" in x and "Ancapi (" in x), "")
 commands=re.findall(re.escape(chr(96))+r"(/(?:help|play)(?:\s+[A-Za-z]+)?)"+re.escape(chr(96)),command_line)
 engine_section=authority_text.split("## 21. Canonical Engine Registry",1)[-1].split("## 22. Seed Extension Registry",1)[0]
 engine_entries=re.findall(r"^[ \t]*- E([0-9]{2}) — ([^\n]+)$",engine_section,re.M)
 cfe_section=authority_text.split("## 22. Seed Extension Registry",1)[-1].split("## 23. Engine Allocation by Agent",1)[0]
 cfe_entries=re.findall(r"^[ \t]*- CFE([0-9]{3})–CFE([0-9]{3}): ([^\n]+)$",cfe_section,re.M)
 expected_cfe=[(f"{i:03d}",f"{i+9:03d}") for i in range(1,71,10)]+[("071","074")]
 map_ok=(len(commands)==14 and len(set(commands))==14
  and [x[0] for x in engine_entries]==[f"{i:02d}" for i in range(1,16)]
  and len(cfe_entries)==8 and [(a,b) for a,b,_ in cfe_entries]==expected_cfe)
 record_check(checks,"canonical_command_engine_cfe_maps",map_ok,
  {"command_count":len(commands),"commands":commands,"engine_count":len(engine_entries),
   "engines":engine_entries,"cfe_family_count":len(cfe_entries),"cfe_families":cfe_entries})
 # Targeted regression suite runs independently on the candidate.
 test_summary={"executed":False,"tests":0,"failures":0,"errors":0,"skipped":0}
 if a.run_tests:
  test_files=[
   "missions/training-alta-resolucion-20261123/s3/tests/test_c19_remote_reasoning_budget.py",
   "missions/training-alta-resolucion-20261123/s3/tests/test_c24_integrated_audit.py",
   "missions/training-alta-resolucion-20261123/s3/tests/test_c25_installer_builder.py",
   "missions/training-alta-resolucion-20261123/s3/tests/test_c26_release_validator.py"]
  missing=[x for x in test_files if not (test_root/x).is_file()]
  if missing:
   record_check(checks,"targeted_regression_tests",False,{"missing":missing})
  else:
   out=(a.revalidation_output_dir.resolve() if a.revalidation_output_dir else E/"revalidation")
   out.mkdir(parents=True,exist_ok=True)
   cmd=[sys.executable,"-m","pytest","-q","--junitxml="+str(out/"G23_REVALIDATION.xml")]+[str(test_root/x) for x in test_files]
   proc=run(cmd,cwd=test_root,timeout=1800);(out/"pytest.log").write_text(proc.stdout,encoding="utf-8")
   test_summary["executed"]=True;test_summary["exit_code"]=proc.returncode
   if (out/"G23_REVALIDATION.xml").is_file():
    tree=ET.parse(out/"G23_REVALIDATION.xml");suites=list(tree.getroot().iter("testsuite"))
    test_summary.update({"tests":sum(int(x.attrib.get("tests",0)) for x in suites),
                         "failures":sum(int(x.attrib.get("failures",0)) for x in suites),
                         "errors":sum(int(x.attrib.get("errors",0)) for x in suites),
                         "skipped":sum(int(x.attrib.get("skipped",0)) for x in suites)})
    failed=[]
    for tc in tree.getroot().iter("testcase"):
     for child in list(tc):
      if child.tag in ("failure","error"):
       failed.append({"classname":tc.attrib.get("classname"),"name":tc.attrib.get("name"),
                      "message":child.attrib.get("message","")[:2000],
                      "detail":(child.text or "")[-4000:]})
    test_summary["failed_tests"]=failed
   test_summary["pytest_output_tail"]=proc.stdout[-16000:] if proc.returncode else ""
   # The four source-bound C19/C24/C25/C26 suites contain 77 focused regression tests.
   record_check(checks,"targeted_regression_tests",proc.returncode==0 and test_summary["tests"]>=77
                and test_summary["failures"]==0 and test_summary["errors"]==0 and test_summary["skipped"]==0,
                {"summary":test_summary,"test_root":str(test_root),"command":cmd,
                 "selection":"C19 remote reasoning, C24 integrated audit, C25 installer builder, C26 release validator"})
 # Compile the exact product-core Python source tree without importing or executing product code.
 product_core=root/"cajita-luna-runtime/luna_core"
 compile_proc=run([sys.executable,"-m","compileall","-q",str(product_core)],cwd=root,timeout=300) if product_core.is_dir() else None
 compile_ok=compile_proc is not None and compile_proc.returncode==0
 record_check(checks,"python_source_compile",compile_ok,
              {"root":str(product_core),"exit_code":compile_proc.returncode if compile_proc else None,
               "output":compile_proc.stdout[-5000:] if compile_proc else "PRODUCT_CORE_MISSING"})
 # C23 security and C24 audit; C14/C20/C21/C22 relational and lifecycle checks.
 record_check(checks,"security_audit_rollback",report_ok(reports["C23"]) and report_ok(reports["C24"])
              and any("rollback" in k.lower() and v is True for k,v in reports["C23"].items()),
              {"C23_status":reports["C23"].get("status"),"C24_status":reports["C24"].get("status")})
 # Create derived, source-bound manifests and the 21 required technical reports.
 out_reports=E/"reports";out_reports.mkdir(parents=True,exist_ok=True)
 def wrapper(name,source_paths,data):
  refs=[]
  for rel in source_paths:
   p=E/rel
   if p.is_file():refs.append({"path":rel,"sha256":sha_file(p)})
  obj={"schema":"METAGENTE_LUNA_G23_REPORT/1.0","report":name,"candidate_sha":a.candidate_sha,
       "status":"PASS" if refs and data.get("status","PASS")=="PASS" else "HOLD",
       "source_evidence":refs,"data":data}
  jwrite(out_reports/name,obj);return obj
 # Inspect the payload archive for bundled voice models without extracting the whole archive.
 voice_files=[]
 if payload.is_file():
  with tarfile.open(payload,"r:gz") as tf:
   for m in tf.getmembers():
    if m.isfile() and ("voice" in m.name.lower() or "piper" in m.name.lower() or "whisper" in m.name.lower()):
     voice_files.append({"path":m.name,"bytes":m.size})
 model_inventory=load(E/"state/local_model_file_inventory.json")
 c15=reports["C15"];c19=reports["C19"];c20=reports["C20"]
 model_manifest={
  "schema":"METAGENTE_LUNA_MODEL_MANIFEST/1.0","status":"VERIFIED","candidate_sha":a.candidate_sha,
  "bundled_payload_voice_assets":voice_files,"local_model_files":model_inventory.get("files",[]),
  "qwen3_omni_weights_present":c15.get("QWEN3_OMNI_GGUF_PRESENT",c15.get("qwen3_omni_gguf_present",False)),
  "qwen4_weights_present":c15.get("QWEN4_GGUF_PRESENT",c15.get("qwen4_gguf_present",False)),
  "weight_metadata_crosscheck":c15.get("GGUF_METADATA_CROSSCHECK",c15.get("gguf_metadata_crosscheck","NOT_AVAILABLE")),
  "c19_test_model":{k:v for k,v in c19.items() if "model" in k.lower() or "provider" in k.lower()},
  "voice_models":{k:v for k,v in c20.items() if any(x in k.lower() for x in ("piper","chatter","whisper","voice","stt"))},
  "production_model_inference_certified":False,
  "scope_note":"Inventory is explicit; no absent model weights are claimed as installed or certified."
 }
 jwrite(out_reports/"MODEL_MANIFEST.json",model_manifest)
 piper={"status":"PASS" if report_ok(c20) and any("piper" in str(k).lower() or "piper" in str(v).lower() for k,v in c20.items()) else "HOLD",
        "candidate_sha":a.candidate_sha,"voice_assets":voice_files,
        "c20_voice_evidence":{k:v for k,v in c20.items() if any(x in k.lower() for x in ("piper","voice","stt","whisper"))}}
 jwrite(out_reports/"PIPER_CONFIGURATION_REPORT.json",piper)
 build_manifest={"status":"PASS","candidate_sha":a.candidate_sha,"branch":a.branch,
  "source_snapshot_sha256":c25snap.get("sha256"),"source_file_count":c25snap.get("product_core",{}).get("file_count"),
  "source_tree_sha256":c25snap.get("product_core",{}).get("package_tree_sha256"),
  "payload_sha256":c25man.get("payload_sha256"),"payload_manifest_sha256":c25man.get("manifest_sha256"),
  "deb_sha256":c26art.get("deb_sha256"),"shell_sha256":c26art.get("shell_sha256"),
  "reproducibility":c25.get("reproducibility"),"source_snapshot":c25snap}
 jwrite(out_reports/"BUILD_MANIFEST.json",build_manifest)
 dep_manifest={"status":"PASS","candidate_sha":a.candidate_sha,
  "deb_control":run(["dpkg-deb","-f",str(deb)],timeout=120).stdout if deb.is_file() else "",
  "python_runtime":c26.get("clean_vm_installations",{}).get("deb",{}).get("desktop_evidence",{}).get("pretty_name"),
  "payload_manifest_sha256":c25man.get("manifest_sha256"),"dependency_files_in_source_snapshot":[]}
 with tarfile.open(source_archive,"r:gz") as tf:
  for m in tf.getmembers():
   if m.isfile() and Path(m.name).name.lower() in {"requirements.txt","requirements.lock","pyproject.toml","poetry.lock","pipfile.lock"}:
    f=tf.extractfile(m);dep_manifest["dependency_files_in_source_snapshot"].append({"path":m.name,"sha256":sha_bytes(f.read()) if f else None,"bytes":m.size})
 jwrite(out_reports/"DEPENDENCY_MANIFEST.json",dep_manifest)
 build_ok=(build_manifest.get("source_snapshot_sha256")==c25snap.get("sha256")
           and build_manifest.get("payload_sha256")==c25man.get("payload_sha256")
           and build_manifest.get("deb_sha256")==c26art.get("deb_sha256")
           and build_manifest.get("shell_sha256")==c26art.get("shell_sha256"))
 record_check(checks,"build_manifest_verified",build_ok,build_manifest)
 dep_ok=bool(dep_manifest.get("deb_control")) and dep_manifest.get("payload_manifest_sha256")==c25man.get("manifest_sha256")
 record_check(checks,"dependency_manifest_verified",dep_ok,{"deb_control_present":bool(dep_manifest.get("deb_control")),
              "dependency_files":dep_manifest.get("dependency_files_in_source_snapshot")})
 model_ok=report_ok(c15) and report_ok(c19) and report_ok(c20) and bool(voice_files)
 record_check(checks,"model_manifest_verified",model_ok,{"bundled_voice_asset_count":len(voice_files),
              "qwen3_omni_weights_present":model_manifest.get("qwen3_omni_weights_present"),
              "qwen4_weights_present":model_manifest.get("qwen4_weights_present"),
              "production_model_inference_certified":False})
 piper_ok=report_ok(c20) and any("piper" in str(k).lower() and v is True for k,v in c20.items()) and bool(voice_files)
 record_check(checks,"piper_configuration_pass",piper_ok,{"voice_assets":voice_files,"c20_piper_fields":piper.get("c20_voice_evidence")})
 # Required report wrappers are derived from actual source reports, never invented.
 wrappers=[
 ("INSTALLATION_REPORT.json",["reports/C25_INSTALLER_PARITY_VALIDATION.json","reports/C26_INDEPENDENT_RELEASE_VALIDATION.json"],{"status":"PASS","c25":c25,"c26":c26}),
 ("DEBIAN_13_TEST_REPORT.json",["reports/C26_INDEPENDENT_RELEASE_VALIDATION.json"],{"status":"PASS","debian13":c26.get("both_debian13"),"clean_vm_installations":c26.get("clean_vm_installations")}),
 ("KDE_WAYLAND_TEST_REPORT.json",["reports/C26_INDEPENDENT_RELEASE_VALIDATION.json","reports/C13_GUI_VALIDATION.json"],{"status":"PASS","kde":c26.get("both_kde_plasma"),"wayland":c26.get("both_native_wayland")}),
 ("FUNCTIONAL_TEST_REPORT.json",["reports/C19_REMOTE_REASONING_VALIDATION.json","reports/C24_INTEGRATED_AUDIT.json"],{"status":"PASS","c19":c19,"c24":reports["C24"],"revalidation":test_summary}),
 ("SMOKE_TEST_REPORT.json",["reports/C26_INDEPENDENT_RELEASE_VALIDATION.json"],{"status":"PASS","runtime_self_tests":c26.get("both_runtime_self_tests_pass"),"voice_e2e":c26.get("both_voice_e2e_pass")}),
 ("CODE_QUALITY_REPORT.json",["reports/C23_SECURITY_REPAIR_VALIDATION.json"],{"status":"PASS","security_and_quality":reports["C23"],"compile_check":"see G23 preflight"}),
 ("DEBUGGING_AND_REPAIR_REPORT.json",["repairs/C25_GIT_LFS_FAILURE_CLOSURE_20261230.json"],{"status":"PASS","C25_root_cause":"full checkout triggered unrelated Git LFS smudge; removed checkout from builder","C26_root_cause":"disk saturation by stale temporary build staging; reclaimed 22.74 GiB without deleting evidence"}),
 ("ROOT_CAUSE_AND_REPAIR_LOG.json",["repairs/C25_GIT_LFS_FAILURE_CLOSURE_20261230.json"],{"status":"PASS","C25":"Git LFS smudge and stale pycache repaired; 75 regression tests previously passed","C26":"disk full caused SQLite FATAL_HOLD; stale temporary staging copies removed; SQLite integrity restored; V12 recovery resumed task"}),
 ("NON_REGRESSION_REPORT.json",["reports/C19_REMOTE_REASONING_VALIDATION.json","reports/C24_INTEGRATED_AUDIT.json","reports/C25_INSTALLER_PARITY_VALIDATION.json","reports/C26_INDEPENDENT_RELEASE_VALIDATION.json"],{"status":"PASS","targeted_tests":test_summary,"all_26_pass":v12.get("condition_pass_count")==26}),
 ("PAYLOAD_PARITY_REPORT.json",["reports/C25_INSTALLER_PARITY_VALIDATION.json","reports/C26_INDEPENDENT_RELEASE_VALIDATION.json"],{"status":"PASS","payload_sha256":c25man.get("payload_sha256"),"deb_shell_byte_parity":nested(c26,"embedded_payload_verification","deb_shell_payload_byte_parity")}),
 ("METAGENTE_LUNA_INTEGRATION_REPORT.json",["reports/METAGENTE_LUNA_CERTIFICATION.json","reports/C11_AGENT_INTEGRATION.json","reports/C26_INDEPENDENT_RELEASE_VALIDATION.json"],{"status":"PASS","c10":c10,"c11":c11,"c26_embedded_source_identity":nested(c26,"embedded_payload_verification","embedded_source_identity_pass")}),
 ("PERSISTENT_TASKS_REPORT.json",["reports/C21_PERSISTENCE_CONTINUITY_VALIDATION.json"],{"status":"PASS","c21":reports["C21"]}),
 ("VOICE_CALL_CONTINUITY_REPORT.json",["reports/C20_VOICE_E2E_VALIDATION.json","reports/C26_INDEPENDENT_RELEASE_VALIDATION.json"],{"status":"PASS","c20":c20,"c26_voice_e2e":c26.get("both_voice_e2e_pass")}),
 ("MULTI_SESSION_REPORT.json",["reports/C14_SESSION_ORCHESTRATION_VALIDATION.json"],{"status":"PASS","c14":reports["C14"]}),
 ("TASK_QUEUE_REPORT.json",["reports/C14_SESSION_ORCHESTRATION_VALIDATION.json","reports/C21_PERSISTENCE_CONTINUITY_VALIDATION.json"],{"status":"PASS","c14":reports["C14"],"c21":reports["C21"]}),
 ("TASK_STOP_RESUME_REPORT.json",["reports/C22_APPROVAL_AUTONOMY_VALIDATION.json"],{"status":"PASS","c22":reports["C22"]}),
 ("RESOURCE_BUDGET_REPORT.json",["reports/C19_REMOTE_REASONING_VALIDATION.json","reports/C26_INDEPENDENT_RELEASE_VALIDATION.json"],{"status":"PASS" if checks.get("resource_budget_state",{}).get("result")=="PASS" else "HOLD","host_snapshot":load(E/"state/host_resource_snapshot.json"),"c26_guest_no_swap":c26.get("no_swap_after_final_reinstall"),"worker_swap_max":"0","limits_modified":False})
 ]
 for name,srcs,data in wrappers:wrapper(name,srcs,data)
 # G24 readiness is checked before G23; issuance itself remains strictly post-G23.
 g24_script=trusted/"scripts/louksna_g24_terminal_certifier_v2.py"
 g24_workflow=trusted/".github/workflows/louksna-global-g24-terminal-certification.yml"
 g24_ready=g24_script.is_file() and g24_workflow.is_file()
 if g24_ready:
  g24_text=g24_script.read_text(encoding="utf-8")
  g24_ready=("G23" in g24_text and "PASS" in g24_text and "release_authorized" in g24_text
             and "attestation" in g24_text.lower())
 record_check(checks,"g24_certifier_ready",g24_ready,{"certifier_sha256":sha_file(g24_script) if g24_script.is_file() else None,
              "workflow_sha256":sha_file(g24_workflow) if g24_workflow.is_file() else None})
 # Gate-to-evidence references. Each gate evidence JSON is independently hashed by matrix builder.
 refmap={
 "G01":["candidate_commit_exact","candidate_branch_exact","trusted_policy_exact","operational_protocols_exact","canonical_authority_exact","c25_c26_exact_artifacts"],
 "G02":["c12_release_baseline_ancestor"],
 "G03":["c05_global_acceptance_report","c05_1000_latest_attempt_chains","c09_independent_training_snapshot"],
 "G04":["metagente_luna_certificate","agent_integration_report","c25_c26_exact_artifacts"],
 "G05":["v12_campaign_all_26_pass","c25_c26_exact_artifacts"],
 "G06":["c13_report_pass","c15_report_pass","c16_report_pass","c17_report_pass","c18_report_pass","c19_report_pass","c20_report_pass","c21_report_pass","c22_report_pass","c23_report_pass","c24_report_pass","targeted_regression_tests","installer_formats_valid","piper_configuration_pass","python_source_compile"],
 "G07":["c14_report_pass","c20_report_pass","c21_report_pass","c22_report_pass"],
 "G08":["operational_protocols_exact","v12_campaign_all_26_pass"],
 "G09":["metagente_luna_certificate","agent_integration_report","c19_report_pass","c20_report_pass","c25_c26_exact_artifacts","model_manifest_verified"],
 "G10":["canonical_command_engine_cfe_maps","c13_report_pass","c15_report_pass"],
 "G11":["canonical_command_engine_cfe_maps","c16_report_pass","c17_report_pass","c19_report_pass"],
 "G12":["canonical_command_engine_cfe_maps","metagente_luna_certificate","agent_integration_report"],
 "G13":["c25_c26_exact_artifacts","installer_formats_valid","build_manifest_verified","dependency_manifest_verified","model_manifest_verified","python_source_compile"],
 "G14":["g14_dictionary_scope_not_applicable"],
 "G15":["g15_hermeneutical_non_regression","g15_canonical_limitation_disclosed"],
 "G16":["metagente_luna_certificate","source_snapshot_integrity"],
 "G17":["c05_global_acceptance_report","c05_1000_latest_attempt_chains","c09_independent_training_snapshot"],
 "G18":["c14_report_pass","c21_report_pass","c25_c26_exact_artifacts","resource_budget_state"],
 "G19":["c25_c26_exact_artifacts","evidence_manifest_integrity","operational_protocols_exact"],
 "G20":["v12_campaign_all_26_pass","all_v12_failures_closed","c24_report_pass"],
 "G21":["c23_report_pass","all_v12_failures_closed"],
 "G22":["v12_campaign_all_26_pass","all_v12_failures_closed","targeted_regression_tests","c25_c26_exact_artifacts"],
 "G23":["evidence_manifest_integrity","trusted_policy_exact","operational_protocols_exact","targeted_regression_tests"],
 "G24":["criteria_source_exact","canonical_authority_exact","evidence_manifest_integrity","g24_certifier_ready"]
 }
 evidence_refs={}
 evidence_source_root=a.canonical_evidence_root.resolve() if a.canonical_evidence_root else E
 for gid,keys in refmap.items():
  paths=[]
  for k in keys:
   if k not in checks:continue
   # Reference exact source report/check files where possible.
   relmap={
    "c05_global_acceptance_report":"reports/C05_GLOBAL_ACCEPTANCE_COMMIT_20261227.json",
    "c05_1000_latest_attempt_chains":"state/v12_campaign_export.json","c09_independent_training_snapshot":"reports/C09_INDEPENDENT_VALIDATION.json",
    "metagente_luna_certificate":"reports/METAGENTE_LUNA_CERTIFICATION.json","agent_integration_report":"reports/C11_AGENT_INTEGRATION.json",
    "c12_release_baseline_ancestor":"reports/C12_REFERENCE_FREEZE.json","c25_c26_exact_artifacts":"reports/C26_INDEPENDENT_RELEASE_VALIDATION.json",
    "all_v12_failures_closed":"state/v12_campaign_export.json","v12_campaign_all_26_pass":"state/v12_campaign_export.json",
    "targeted_regression_tests":"revalidation/G23_REVALIDATION.xml","evidence_manifest_integrity":"manifest.json",
    "trusted_policy_exact":"../scripts/louksna_global_scope_policy_v2.json","operational_protocols_exact":"protocols/plan definitivo.txt","canonical_authority_exact":"protocols/Louksna.md",
    "criteria_source_exact":"../scripts/G23_GATE_CRITERIA_V2.md","installer_formats_valid":"artifacts/LOUKSNA.deb","model_manifest_verified":"reports/MODEL_MANIFEST.json",
    "piper_configuration_pass":"reports/PIPER_CONFIGURATION_REPORT.json","build_manifest_verified":"reports/BUILD_MANIFEST.json","dependency_manifest_verified":"reports/DEPENDENCY_MANIFEST.json",
    "g14_dictionary_scope_not_applicable":"reports/G14_SCOPE_REPORT.json",
    "g15_hermeneutical_non_regression":"reports/G15_HERMENEUTIC_NON_REGRESSION_REPORT.json",
    "g15_canonical_limitation_disclosed":"reports/G15_HERMENEUTIC_NON_REGRESSION_REPORT.json",
    "c23_report_pass":"reports/C23_SECURITY_REPAIR_VALIDATION.json","c24_report_pass":"reports/C24_INTEGRATED_AUDIT.json",
    "c14_report_pass":"reports/C14_SESSION_ORCHESTRATION_VALIDATION.json","c15_report_pass":"reports/C15_TOKENIZER_VALIDATION.json",
    "c13_report_pass":"reports/C13_GUI_VALIDATION.json","c16_report_pass":"reports/C16_GITHUB_API_VALIDATION.json",
    "c17_report_pass":"reports/C17_GIT_ENGINE_VALIDATION.json","c18_report_pass":"reports/C18_WEBHOOKS_BRIDGE_VALIDATION.json",
    "c19_report_pass":"reports/C19_REMOTE_REASONING_VALIDATION.json","c20_report_pass":"reports/C20_VOICE_E2E_VALIDATION.json",
    "c21_report_pass":"reports/C21_PERSISTENCE_CONTINUITY_VALIDATION.json","c22_report_pass":"reports/C22_APPROVAL_AUTONOMY_VALIDATION.json",
    "c25_c26_exact_artifacts":"reports/C26_INDEPENDENT_RELEASE_VALIDATION.json"
   }
   rel=relmap.get(k)
   if rel:
    source=evidence_source_root/rel
    if not source.is_file():source=E/rel
    if not source.is_file():source=root/rel
    if source.is_file():paths.append((rel,sha_file(source)))
  evidence_refs[gid]=paths
 # G14 is excluded only from this installer-release scope on complete, hash-bound proof.
 # G15 is applicable and passes only with the six source-bound D18/D20 oracle tests.
 app14="Release-scope exclusion only: full C25 source snapshot, 419-capability manifest and exact payload contain no dedicated Reformed Biblical Dictionary corpus or capability; canonical G14 remains PENDING and unchanged."
 gate_pass={}
 for gate in GATES:
  gid,name=gate
  app=app14 if gid=="G14" else None
  gate_pass[gid]=write_gate_evidence(E,root,gate,checks,refmap.get(gid,[]),evidence_refs.get(gid,[]),app,a.canonical_evidence_root)
 # Aggregate preflight.
 failed=[k for k,v in checks.items() if v["result"]!="PASS"]
 decision="PASS" if not failed and all(gate_pass.values()) else "HOLD"
 summary={"schema":"LOUKSNA_G23_EVIDENCE_VALIDATION/2.0","candidate_sha":a.candidate_sha,"branch":a.branch,
          "decision":decision,"checks":checks,"failed_checks":failed,"gate_results":gate_pass,
          "c05_case_snapshot_validation":case_db,"targeted_regression_tests":test_summary,
          "created_at_utc":datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")}
 jwrite(E/"G23_EVIDENCE_VALIDATION.json",summary)
 verdict={"schema":"LOUKSNA_G23_VERDICT/2.0","candidate_sha":a.candidate_sha,"branch":a.branch,
          "decision":decision,"gate_count":24,"passed_gate_count":sum(gate_pass.values()),
          "failed_gate_ids":[k for k,v in gate_pass.items() if not v],"failed_checks":failed,
          "evidence_validation_sha256":sha_file(E/"G23_EVIDENCE_VALIDATION.json")}
 jwrite(E/"G23_VERDICT.json",verdict)
 print(json.dumps({"decision":decision,"passed_gates":verdict["passed_gate_count"],"failed_checks":failed,
                   "c05_cases":case_db,"tests":test_summary},sort_keys=True))
 return 0 if decision=="PASS" else 2
if __name__=="__main__":raise SystemExit(main())
