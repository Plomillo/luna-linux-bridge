#!/usr/bin/env python3
"""Default-branch trusted G22/G23/G24 assurance for the exact CUSTOSZ V11 ZIPAPP."""
from __future__ import annotations
import argparse, hashlib, json, os, re, subprocess, sys, urllib.request, zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

V10_COMMIT="da31a965349474787cd09f0f1f842fc8a6921056"
V10_SHA="6c5f199d5bc539fcd116059602021aed6a88873365a9b5525b2dc28a54d518a3"
V10_SIZE=518300
V10_RUN=51902338314
V11_SCOPE="CUSTOSZV11_DURABLE_PERSISTENCE_FENCING_OUTBOX_AND_V10_PRESERVATION"
V11_SCOPE_SCHEMA="CUSTOSZV11_STANDALONE_SOFTWARE_SCOPE/1.0"
G22_SCHEMA="CUSTOSZV11_G22_TESTED_SCOPE/1.0"
G23_SCHEMA="CUSTOSZV11_G23_INDEPENDENT_VALIDATION/1.0"
G24_SCHEMA="CUSTOSZV11_G24_SOFTWARE_SCOPE_CERTIFICATE/1.0"
G23_ID="CUSTOSZV11_G23_GITHUB_ATTESTED_WORKFLOW_RUN"
EXPECTED_V10_TESTS=16
EXPECTED_V11_TESTS=25
ALLOWED=(
 ".github/workflows/custoszv11-build.yml","build_custoszv11.py","custoszv11/",
 "formal/crfu/CUSTOSZV11Durability.agda","tests/test_custoszv11.py",
 "tests/custoszv10_baseline_probe.py","docs/custoszv11-persistence-and-formal-validation.md"
)

def sha(data: bytes)->str: return hashlib.sha256(data).hexdigest()
def file_sha(path: Path)->str:
 h=hashlib.sha256()
 with path.open("rb") as f:
  for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
 return h.hexdigest()
def read(path: Path):
 value=json.loads(path.read_text(encoding="utf-8"))
 if not isinstance(value,dict): raise ValueError("JSON_ROOT_NOT_OBJECT")
 return value
def write(path: Path,value:dict):
 path.parent.mkdir(parents=True,exist_ok=True)
 path.write_text(json.dumps(value,sort_keys=True,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
def single(root: Path,name: str)->Path:
 found=[p for p in root.rglob(name) if p.is_file()]
 if len(found)!=1: raise ValueError(f"MISSING_OR_AMBIGUOUS:{name}:{len(found)}")
 return found[0]
def now()->str: return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
def git(root: Path,*args:str)->str:
 return subprocess.check_output(["git","-C",str(root),*args],text=True,timeout=30).strip()
def zip_checked(path:Path):
 if path.is_symlink() or not path.is_file(): raise ValueError("PACKAGE_MISSING_OR_SYMLINK")
 z=zipfile.ZipFile(path)
 names=z.namelist()
 if len(names)!=len(set(names)): raise ValueError("DUPLICATE_ZIP_MEMBER")
 for info in z.infolist():
  p=PurePosixPath(info.filename)
  if p.is_absolute() or ".." in p.parts: raise ValueError("UNSAFE_ZIP_MEMBER:"+info.filename)
  mode=(info.external_attr>>16)&0xFFFF
  if mode&0o170000==0o120000: raise ValueError("SYMLINK_MEMBER:"+info.filename)
 if z.testzip() is not None: raise ValueError("ZIP_CRC_FAILURE")
 return z,names

def g22(a):
 cand=Path(a.candidate_dir).resolve(); src=Path(a.candidate_source).resolve()
 trusted=Path(a.trusted_source).resolve(); parent=Path(a.parent_dir).resolve()
 failures=[]
 package=single(cand,"CUSTOSZV11.pyz")
 report=read(single(cand,"custoszv11-build-report.json"))
 repro=read(single(cand,"custoszv11-reproducibility.json"))
 baseline=single(cand,"v10-baseline-tests.log").read_text(encoding="utf-8",errors="replace")
 characterization=read(single(cand,"v10-baseline-characterization.json"))
 v11log=single(cand,"v11-p01-p15.log").read_text(encoding="utf-8",errors="replace")
 parent_package=single(parent,"CUSTOSZV10.pyz")
 parent_cert_path=single(parent,"CUSTOSZV10_CERTIFICATE.json")
 parent_cert=read(parent_cert_path)
 parent_attestation=Path(a.parent_attestation_verification)
 if not parent_attestation.is_file() or parent_attestation.stat().st_size==0:
  failures.append("V10_PARENT_G24_ATTESTATION_VERIFICATION_MISSING")
 if parent_package.stat().st_size!=V10_SIZE or file_sha(parent_package)!=V10_SHA: failures.append("V10_PARENT_PACKAGE_IDENTITY_MISMATCH")
 expected_parent={
  "candidate_commit_sha":V10_COMMIT,"candidate_package_sha256":V10_SHA,
  "candidate_package_size_bytes":V10_SIZE,"decision":"CERTIFIED_FOR_DECLARED_STANDALONE_SOFTWARE_SCOPE",
  "certification":"CERTIFIED_FOR_DECLARED_SCOPE","package_scope_certified":True,
  "operational_authorization":"NOT_GRANTED","canonical_promotion":"NOT_AUTHORIZED",
  "activation_authorized":False,"failures":[]
 }
 for k,v in expected_parent.items():
  if parent_cert.get(k)!=v: failures.append("V10_PARENT_CERTIFICATE_MISMATCH:"+k)
 if git(src,"rev-parse","HEAD")!=a.candidate_sha: failures.append("V11_SOURCE_COMMIT_MISMATCH")
 changed=git(src,"diff","--name-only",V10_COMMIT,a.candidate_sha).splitlines()
 unexpected=[p for p in changed if not any(p==x or p.startswith(x) for x in ALLOWED)]
 if unexpected: failures.append("OUT_OF_SCOPE_SOURCE_CHANGE:"+",".join(unexpected))
 for name in ("Louksna.md","PUAC2.md"):
  t=trusted/name; c=src/name
  if not t.is_file() or not c.is_file() or file_sha(t)!=file_sha(c): failures.append("CANONICAL_AUTHORITY_DRIFT:"+name)
 z,names=zip_checked(package)
 try:
  required={"__main__.py","custoszv11/cli.py","custoszv11/crfu/durable_store.py",
   "custoszv11/crfu/github_runtime.py","custoszv11/data/CUSTOSZV10-CERTIFIED.pyz",
   "custoszv11/data/certification_scope.json","custoszv11/data/build_manifest.json",
   "custoszv10/crfu/github_lifecycle.py","custoszv9/crfu/coordinator.py","custoszv8/core.py"}
  if not required.issubset(set(names)): failures.append("V11_REQUIRED_MEMBER_MISSING")
  embedded=z.read("custoszv11/data/CUSTOSZV10-CERTIFIED.pyz")
  if len(embedded)!=V10_SIZE or sha(embedded)!=V10_SHA: failures.append("EMBEDDED_V10_PARENT_MISMATCH")
  with zipfile.ZipFile(parent_package) as pz:
   for name in pz.namelist():
    if name=="__main__.py" or name.endswith("/"): continue
    if name not in names or z.read(name)!=pz.read(name): failures.append("V10_MEMBER_MUTATED:"+name)
  scope_bytes=z.read("custoszv11/data/certification_scope.json")
  scope= json.loads(scope_bytes)
  manifest=json.loads(z.read("custoszv11/data/build_manifest.json"))
  for f in (src/"custoszv11").rglob("*"):
   if f.is_file() and "__pycache__" not in f.parts:
    rel=f.relative_to(src).as_posix()
    if rel not in names or z.read(rel)!=f.read_bytes():
     failures.append("V11_RUNTIME_SOURCE_PACKAGE_BYTE_MISMATCH:"+rel)
 finally: z.close()
 source_scope=src/"custoszv11/data/certification_scope.json"
 trusted_scope=trusted/"scripts/custoszv11_scope_policy.json"
 if not source_scope.is_file() or not trusted_scope.is_file(): failures.append("V11_SCOPE_POLICY_MISSING")
 else:
  if source_scope.read_bytes()!=trusted_scope.read_bytes() or scope_bytes!=source_scope.read_bytes(): failures.append("V11_SCOPE_POLICY_BYTE_MISMATCH")
 if scope.get("schema")!=V11_SCOPE_SCHEMA or scope.get("scope_id")!=V11_SCOPE: failures.append("V11_SCOPE_IDENTITY_INVALID")
 if manifest.get("source_commit")!=a.candidate_sha: failures.append("V11_MANIFEST_SOURCE_COMMIT_MISMATCH")
 if manifest.get("parent",{}).get("sha256")!=V10_SHA or manifest.get("parent",{}).get("size_bytes")!=V10_SIZE: failures.append("V11_MANIFEST_PARENT_MISMATCH")
 if manifest.get("scope",{}).get("sha256")!=sha(scope_bytes): failures.append("V11_MANIFEST_SCOPE_HASH_MISMATCH")
 formal=src/"formal/crfu/CUSTOSZV11Durability.agda"
 formal_record=manifest.get("formal_source",{})
 if not formal.is_file() or formal_record.get("sha256")!=file_sha(formal): failures.append("V11_FORMAL_SOURCE_HASH_MISMATCH")
 if formal_record.get("embedded_in_runtime") is not False: failures.append("V11_FORMAL_SOURCE_EMBED_FLAG_INVALID")
 # Package report and independent campaign evidence.
 package_sha=file_sha(package)
 if report.get("schema")!="CUSTOSZV11_BUILD_REPORT/1.0" or report.get("status")!="PASS_BUILD_ONLY_NOT_CERTIFIED": failures.append("V11_BUILD_REPORT_NOT_PASS")
 if report.get("source_commit")!=a.candidate_sha or report.get("package_sha256")!=package_sha or report.get("package_size_bytes")!=package.stat().st_size: failures.append("V11_BUILD_REPORT_IDENTITY_MISMATCH")
 if report.get("parent_v10_sha256")!=V10_SHA or report.get("parent_v10_byte_exact") is not True: failures.append("V11_BUILD_REPORT_PARENT_MISMATCH")
 if repro.get("schema")!="CUSTOSZV11_REPRODUCIBILITY/1.0" or repro.get("status")!="PASS": failures.append("V11_REPRODUCIBILITY_NOT_PASS")
 if repro.get("source_commit")!=a.candidate_sha or repro.get("first_sha256")!=package_sha or repro.get("second_sha256")!=package_sha: failures.append("V11_REPRODUCIBILITY_BINDING_MISMATCH")
 if not re.search(r"Ran\s+"+str(EXPECTED_V10_TESTS)+r"\s+tests?\s+in\s+",baseline) or not re.search(r"^\s*OK\s*$",baseline,re.M): failures.append("V10_BASELINE_TESTS_NOT_PASS")
 if characterization.get("artifact_sha256")!=V10_SHA or characterization.get("artifact_size_bytes")!=V10_SIZE: failures.append("V10_BASELINE_CHARACTERIZATION_IDENTITY_MISMATCH")
 checks=characterization.get("checks",{})
 expected_baseline={
  "P01_26_process_sqlite_reopen":"PARTIAL_BASELINE_EVIDENCE",
  "P02_sigkill_recovery":"NOT_PROVEN",
  "P03_sqlite_transaction_recovery":"PARTIAL",
  "P04_transactional_outbox":"GAP_CONFIRMED",
  "P05_checkpoint_integrity":"PASS_EXISTING_CAPABILITY",
  "P06_idempotency":"PASS_EXISTING_CAPABILITY",
  "P07_accepted_lost_response":"PASS_EXISTING_TEST",
  "P08_unbounded_reconciliation":"GAP_CONFIRMED",
  "P09_fencing_leases":"GAP_CONFIRMED",
  "P10_artifact_digest_recovery":"NOT_PROVEN",
  "P11_tamper_detection":"PASS_EXISTING_CAPABILITY",
  "P12_backup_restore":"GAP_CONFIRMED",
  "P13_real_github_integration":"PASS_READ_ONLY_ONLY",
  "P14_repeated_restart_resilience":"NOT_PROVEN",
  "P15_v10_parent_regression":"PASS_PARENT_IDENTITY"}

 if set(checks)!=set(expected_baseline): failures.append("V10_BASELINE_CHECK_SET_MISMATCH")
 for key,status in expected_baseline.items():
  if checks.get(key,{}).get("status")!=status: failures.append("V10_BASELINE_CLASSIFICATION_MISMATCH:"+key)
 if not re.search(r"Ran\s+"+str(EXPECTED_V11_TESTS)+r"\s+tests?\s+in\s+",v11log) or not re.search(r"^\s*OK\s*$",v11log,re.M): failures.append("V11_P01_P15_LOG_NOT_PASS")
 value={"schema":G22_SCHEMA,"status":"PASS" if not failures else "FAIL",
  "tested_scope_result":"PASS" if not failures else "FAIL","candidate_commit_sha":a.candidate_sha,
  "candidate_package_sha256":package_sha,"candidate_package_size_bytes":package.stat().st_size,
  "trusted_workflow_sha":a.trusted_workflow_sha,"scope_id":V11_SCOPE,"scope_sha256":sha(scope_bytes),
  "parent_v10_commit_sha":V10_COMMIT,"parent_v10_package_sha256":V10_SHA,
  "parent_v10_package_size_bytes":V10_SIZE,"parent_v10_certificate_sha256":file_sha(parent_cert_path),
  "parent_v10_g24_attestation_verification_sha256":file_sha(parent_attestation) if parent_attestation.is_file() else None,
  "changed_paths":changed,"canonical_authority_byte_identity":True,
  "v10_archive_members_byte_preserved":True,"baseline_v10_test_count":EXPECTED_V10_TESTS,
  "v11_test_count":EXPECTED_V11_TESTS,"formal_source_sha256":formal_record.get("sha256"),
  "failures":sorted(set(failures)),"operational_authorization":"NOT_GRANTED",
  "canonical_promotion":"NOT_AUTHORIZED","checked_at_utc":now()}
 write(Path(a.out),value); print(json.dumps(value,sort_keys=True,indent=2))
 return 0 if not failures else 2

def g23(a):
 cand=Path(a.candidate_dir).resolve(); src=Path(a.candidate_source).resolve()
 package=single(cand,"CUSTOSZV11.pyz"); g22=read(Path(a.g22))
 failures=[]
 if g22.get("schema")!=G22_SCHEMA or g22.get("tested_scope_result")!="PASS": failures.append("G22_NOT_PASS")
 if g22.get("candidate_commit_sha")!=a.candidate_sha or g22.get("candidate_package_sha256")!=file_sha(package): failures.append("G22_PACKAGE_BINDING_MISMATCH")
 env={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"HOME":os.environ.get("RUNNER_TEMP","/tmp"),
      "LANG":"C.UTF-8","PYTHONNOUSERSITE":"1","PYTHONDONTWRITEBYTECODE":"1",
      "CUSTOSZV11_WORKSPACE":str(src)}
 code=("import sys,unittest; "
       f"sys.path.insert(0,{str(package)!r}); "
       f"sys.path.insert(0,{str(src/'tests')!r}); "
       f"s=unittest.defaultTestLoader.discover({str(src/'tests')!r},pattern='test_custoszv11.py'); "
       "r=unittest.TextTestRunner(verbosity=2).run(s); "
       "sys.exit(0 if r.wasSuccessful() else 1)")
 test=subprocess.run([sys.executable,"-I","-c",code],cwd=str(Path(a.work_dir)),env=env,capture_output=True,text=True,timeout=900)
 test_text=test.stdout+test.stderr
 if test.returncode!=0: failures.append("V11_INDEPENDENT_P01_P15_TESTS_FAILED")
 if not re.search(r"Ran\s+"+str(EXPECTED_V11_TESTS)+r"\s+tests?\s+in\s+",test_text) or not re.search(r"^\s*OK\s*$",test_text,re.M): failures.append("V11_INDEPENDENT_TEST_COUNT_OR_RESULT_INVALID")
 agda=subprocess.run([a.agda,"--no-libraries","--safe","--without-K","-i",str(src),str(src/"formal/crfu/CUSTOSZV11Durability.agda")],
                     cwd=str(src),capture_output=True,text=True,timeout=300)
 if agda.returncode!=0: failures.append("V11_AGDA_FORMAL_MODEL_FAILED")
 req=urllib.request.Request("https://api.github.com/repos/Plomillo/luna-linux-bridge/actions/runs/51902338314",
                            headers={"Accept":"application/vnd.github+json","User-Agent":"CUSTOSZV11-G23-read-only"})
 try:
  with urllib.request.urlopen(req,timeout=20) as response: live=json.loads(response.read(1024*1024).decode("utf-8"))
  live_ok=live.get("id")==V10_RUN and live.get("conclusion")=="success"
 except Exception as exc:
  live={"error":type(exc).__name__}; live_ok=False
 if not live_ok: failures.append("LIVE_GITHUB_READ_ONLY_PROBE_FAILED")
 value={"schema":G23_SCHEMA,"status":"PASS" if not failures else "FAIL",
  "tested_scope_result":"PASS" if not failures else "FAIL","candidate_commit_sha":a.candidate_sha,
  "candidate_package_sha256":file_sha(package),"candidate_package_size_bytes":package.stat().st_size,
  "trusted_workflow_sha":a.trusted_workflow_sha,"validator_identity":G23_ID,
  "independent_test_count":EXPECTED_V11_TESTS,"test_returncode":test.returncode,
  "test_output_sha256":sha(test_text.encode()),"test_output_tail":test_text[-6000:],
  "agda_returncode":agda.returncode,"agda_output_sha256":sha((agda.stdout+agda.stderr).encode()),
  "agda_version":subprocess.run([a.agda,"--version"],capture_output=True,text=True).stdout.strip(),
  "live_github_rest_mode":"READ_ONLY","live_github_result":{"id":live.get("id"),"conclusion":live.get("conclusion"),"head_sha":live.get("head_sha")},
  "production_dispatches_performed":False,"failures":sorted(set(failures)),
  "operational_authorization":"NOT_GRANTED","canonical_promotion":"NOT_AUTHORIZED","checked_at_utc":now()}
 write(Path(a.out),value); print(json.dumps(value,sort_keys=True,indent=2))
 return 0 if not failures else 2

def g24(a):
 cand=Path(a.candidate_dir).resolve(); package=single(cand,"CUSTOSZV11.pyz")
 g22=read(Path(a.g22)); g23=read(Path(a.g23)); att=Path(a.g23_attestation_verification)
 failures=[]
 if g22.get("tested_scope_result")!="PASS" or g23.get("tested_scope_result")!="PASS": failures.append("G22_OR_G23_NOT_PASS")
 if g22.get("candidate_package_sha256")!=file_sha(package) or g23.get("candidate_package_sha256")!=file_sha(package): failures.append("EXACT_PACKAGE_DIGEST_DISAGREEMENT")
 if g22.get("candidate_commit_sha")!=a.candidate_sha or g23.get("candidate_commit_sha")!=a.candidate_sha: failures.append("EXACT_SOURCE_COMMIT_DISAGREEMENT")
 if g23.get("validator_identity")!=G23_ID or g23.get("independent_test_count")!=EXPECTED_V11_TESTS: failures.append("G23_VALIDATOR_OR_TEST_SCOPE_INVALID")
 if not att.is_file() or att.stat().st_size==0: failures.append("G23_SIGSTORE_ATTESTATION_VERIFICATION_MISSING")
 cert={"schema":G24_SCHEMA,"scope_id":V11_SCOPE,
  "decision":"CERTIFIED_FOR_DECLARED_STANDALONE_SOFTWARE_SCOPE" if not failures else "HOLD",
  "certification":"CERTIFIED_FOR_DECLARED_SCOPE" if not failures else "NOT_GRANTED",
  "package_scope_certified":not failures,"candidate_commit_sha":a.candidate_sha,
  "candidate_package_sha256":file_sha(package),"candidate_package_size_bytes":package.stat().st_size,
  "trusted_workflow_sha":a.trusted_workflow_sha,
  "g22_record_sha256":file_sha(Path(a.g22)),"g23_record_sha256":file_sha(Path(a.g23)),
  "g23_attestation_verification_sha256":file_sha(att) if att.is_file() else None,
  "g22_tested_scope_result":g22.get("tested_scope_result"),
  "g23_tested_scope_result":g23.get("tested_scope_result"),
  "formal_model_typecheck":"PASS" if g23.get("agda_returncode")==0 else "FAIL",
  "independent_test_count":g23.get("independent_test_count"),
  "live_github_rest_mode":g23.get("live_github_rest_mode"),
  "production_dispatches_performed":False,"operational_authorization":"NOT_GRANTED",
  "canonical_promotion":"NOT_AUTHORIZED","full_release_eligible":False,
  "failures":sorted(set(failures)),"issued_at_utc":now()}
 write(Path(a.out),cert); print(json.dumps(cert,sort_keys=True,indent=2))
 return 0 if not failures else 2

def main():
 p=argparse.ArgumentParser(); sub=p.add_subparsers(dest="command",required=True)
 x=sub.add_parser("g22")
 for n in ("candidate_dir","candidate_source","trusted_source","candidate_sha","trusted_workflow_sha","parent_dir","parent_attestation_verification","out"): x.add_argument("--"+n.replace("_","-"),required=True)
 x=sub.add_parser("g23")
 for n in ("candidate_dir","candidate_source","candidate_sha","trusted_workflow_sha","g22","agda","work_dir","out"): x.add_argument("--"+n.replace("_","-"),required=True)
 x=sub.add_parser("g24")
 for n in ("candidate_dir","candidate_sha","trusted_workflow_sha","g22","g23","g23_attestation_verification","out"): x.add_argument("--"+n.replace("_","-"),required=True)
 a=p.parse_args()
 return {"g22":g22,"g23":g23,"g24":g24}[a.command](a)

if __name__=="__main__": raise SystemExit(main())
