#!/usr/bin/env python3
"""Trusted G22/G23/G24 assurance for the exact CUSTOSZ V12 ZIPAPP."""
from __future__ import annotations
import argparse, hashlib, json, os, re, subprocess, sys, tempfile, zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

V11_COMMIT="f431b0a8ba25bd62771e45f066134b7c01daf287"
V11_SHA="675cf73f5ab2feed0dc19c2cc2581cb8e769400b74e4eb4b93b3b4f08b2f8057"
V11_SIZE=1047830
V11_WORKFLOW_SHA="ca36a347fe1bfa1557c56a0c24829c691537bcde"
V12_SCOPE="CUSTOSZV12_CAMPAIGN_RUNTIME_SCOPE/1.1"
G22_SCHEMA="CUSTOSZV12_G22_TESTED_SCOPE/1.0"
G23_SCHEMA="CUSTOSZV12_G23_INDEPENDENT_VALIDATION/1.0"
G24_SCHEMA="CUSTOSZV12_G24_SOFTWARE_SCOPE_CERTIFICATE/1.0"
MIN_TESTS=13

def sha(b:bytes)->str: return hashlib.sha256(b).hexdigest()
def fsha(p:Path)->str: return sha(p.read_bytes())
def read(p:Path): return json.loads(p.read_text(encoding="utf-8"))
def write(p:Path,v):
 p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(v,sort_keys=True,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
def now(): return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
def git(root:Path,*args): return subprocess.check_output(["git","-C",str(root),*args],text=True,timeout=60).strip()
def single(root:Path,name:str):
 xs=[p for p in root.rglob(name) if p.is_file()]
 if len(xs)!=1: raise ValueError(f"EXPECTED_ONE_{name}_FOUND_{len(xs)}")
 return xs[0]
def checked_zip(p:Path):
 if p.is_symlink() or not p.is_file(): raise ValueError("CANDIDATE_PACKAGE_MISSING_OR_SYMLINK")
 z=zipfile.ZipFile(p); names=z.namelist()
 if len(names)!=len(set(names)): raise ValueError("DUPLICATE_ZIP_MEMBER")
 for x in z.infolist():
  q=PurePosixPath(x.filename)
  if q.is_absolute() or ".." in q.parts: raise ValueError("UNSAFE_ZIP_PATH")
  if ((x.external_attr>>16)&0o170000)==0o120000: raise ValueError("SYMLINK_MEMBER_FORBIDDEN")
 if z.testzip() is not None: raise ValueError("ZIP_CRC_FAILURE")
 return z,names

def verify_v11_parent(z,failures):
 parent=z.read("custoszv12/data/CUSTOSZV11-CERTIFIED.pyz")
 cert_bytes=z.read("custoszv12/data/CUSTOSZV11_CERTIFICATE.json")
 g24=json.loads(z.read("custoszv12/data/CUSTOSZV11_G24_ATTESTATION_VERIFICATION.json"))
 cert=json.loads(cert_bytes)
 if len(parent)!=V11_SIZE or sha(parent)!=V11_SHA: failures.append("V11_PARENT_PACKAGE_DIGEST_MISMATCH")
 required={"schema":"CUSTOSZV11_G24_SOFTWARE_SCOPE_CERTIFICATE/1.0",
  "candidate_commit_sha":V11_COMMIT,"candidate_package_sha256":V11_SHA,
  "candidate_package_size_bytes":V11_SIZE,"decision":"CERTIFIED_FOR_DECLARED_STANDALONE_SOFTWARE_SCOPE",
  "package_scope_certified":True,"operational_authorization":"NOT_GRANTED",
  "canonical_promotion":"NOT_AUTHORIZED","production_dispatches_performed":False,"failures":[]}
 for k,v in required.items():
  if cert.get(k)!=v: failures.append("V11_PARENT_CERTIFICATE_FIELD_MISMATCH:"+k)
 if not isinstance(g24,list) or len(g24)!=1:
  failures.append("V11_PARENT_G24_VERIFICATION_SHAPE_INVALID")
 else:
  vr=g24[0].get("verificationResult",{})
  subjects=vr.get("statement",{}).get("subject",[])
  if not subjects or subjects[0].get("digest",{}).get("sha256")!=sha(cert_bytes):
   failures.append("V11_PARENT_G24_CERTIFICATE_SUBJECT_MISMATCH")
  if not vr.get("verifiedTimestamps"): failures.append("V11_PARENT_G24_REKOR_TIMESTAMP_MISSING")
  identity=json.dumps(vr.get("verifiedIdentity",{}),sort_keys=True)
  if V11_WORKFLOW_SHA not in json.dumps(vr): failures.append("V11_PARENT_G24_TRUSTED_WORKFLOW_MISMATCH")
 return parent,cert_bytes,g24,cert

def g22(a):
 artifact=Path(a.candidate_dir).resolve(); source=Path(a.candidate_source).resolve(); trusted=Path(a.trusted_source).resolve()
 package=single(artifact,"CUSTOSZV12.pyz"); report=read(single(artifact,"CUSTOSZV12-build-report.json"))
 failures=[]; z,names=checked_zip(package)
 try:
  required={"__main__.py","custoszv11/crfu/durable_store.py","custoszv12/campaign_runtime.py",
   "custoszv12/cli.py","custoszv12/data/certification_scope.json",
   "custoszv12/data/build_manifest.json","custoszv12/contracts/PROTODEFINITIVO.txt",
   "custoszv12/contracts/PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt",
   "custoszv12/data/CUSTOSZV11-CERTIFIED.pyz","custoszv12/data/CUSTOSZV11_CERTIFICATE.json",
   "custoszv12/data/CUSTOSZV11_G24_ATTESTATION_VERIFICATION.json",
   "custoszv12/data/custoszv12-recovery.service"}
  if not required.issubset(set(names)): failures.append("V12_REQUIRED_ARCHIVE_MEMBER_MISSING")
  parent,cert_bytes,g24,cert=verify_v11_parent(z,failures)
  scope_bytes=z.read("custoszv12/data/certification_scope.json")
  scope=json.loads(scope_bytes); manifest=json.loads(z.read("custoszv12/data/build_manifest.json"))
  contract=z.read("custoszv12/contracts/PROTODEFINITIVO.txt")
  program=z.read("custoszv12/contracts/PROGRAMA_DE_ENTRENAMIENTO_DE_ALTA_RESOLUCION.txt")
  if sha(scope_bytes)!=fsha(trusted/"scripts/custoszv12_scope_policy.json"): failures.append("V12_TRUSTED_SCOPE_POLICY_BYTE_MISMATCH")
  if scope.get("schema")!=V12_SCOPE or scope.get("artifact_id")!="CUSTOSZV12": failures.append("V12_SCOPE_IDENTITY_INVALID")
  if sha(contract)!=manifest.get("contract",{}).get("sha256"): failures.append("V12_CONTRACT_HASH_MISMATCH")
  if sha(program)!=manifest.get("training_program",{}).get("sha256"): failures.append("V12_TRAINING_PROGRAM_HASH_MISMATCH")
  if manifest.get("contract",{}).get("git_blob_sha")!="c40ca28ef8e515b25c8d8c6b035d4e0a8eebe2bf": failures.append("V12_CONTRACT_SOURCE_BLOB_MISMATCH")
  if manifest.get("training_program",{}).get("git_blob_sha")!="c259b6bca37fdfc9711ffda07b3e388e3b9774ff": failures.append("V12_TRAINING_SOURCE_BLOB_MISMATCH")
  if manifest.get("parent",{}).get("g24_verification_sha256")!=sha(z.read("custoszv12/data/CUSTOSZV11_G24_ATTESTATION_VERIFICATION.json")): failures.append("V11_G24_EVIDENCE_HASH_MISMATCH")
  expected_components={"CampaignController","ConditionRegistry","AttemptRegistry","CheckpointSchema","RecoverySupervisor","BoundedMissionScheduler","FailureRegistry","AcceptanceGate","IndependentValidationAdapter","StartupService"}
  if set(scope.get("components",[]))!=expected_components: failures.append("V12_COMPONENT_REGISTRY_MISMATCH")
  if set(manifest.get("components",[]))!=expected_components: failures.append("V12_BUILD_MANIFEST_COMPONENT_REGISTRY_MISMATCH")
  if (manifest.get("condition_count")!=26 or manifest.get("training_program",{}).get("case_count")!=1000 or
      manifest.get("training_program",{}).get("theoretical_case_count")!=50 or manifest.get("theoretical_case_count")!=50):
   failures.append("V12_MANIFEST_POPULATION_INVALID")
  unit_bytes=z.read("custoszv12/data/custoszv12-recovery.service")
  if manifest.get("systemd_unit",{}).get("path")!="custoszv12/data/custoszv12-recovery.service" or manifest.get("systemd_unit",{}).get("sha256")!=sha(unit_bytes):
   failures.append("V12_SYSTEMD_UNIT_HASH_OR_PATH_MISMATCH")
  if manifest.get("parent",{}).get("package_sha256")!=V11_SHA or manifest.get("parent",{}).get("embedded_byte_exact") is not True: failures.append("V12_PARENT_MANIFEST_INVALID")
  if manifest.get("parent",{}).get("certificate_sha256")!=sha(cert_bytes): failures.append("V12_PARENT_CERTIFICATE_HASH_MISMATCH")
  if manifest.get("parent",{}).get("g24_verification_sha256")!=sha(z.read("custoszv12/data/CUSTOSZV11_G24_ATTESTATION_VERIFICATION.json")): failures.append("V12_PARENT_G24_HASH_MISMATCH")
  if report.get("status")!="PASS" or report.get("artifact_sha256")!=fsha(package) or report.get("source_commit")!=manifest.get("source_commit") or report.get("size_bytes")!=package.stat().st_size: failures.append("V12_BUILD_REPORT_BINDING_INVALID")
  if report.get("parent_v11_sha256")!=V11_SHA or report.get("parent_v11_byte_exact") is not True: failures.append("V12_BUILD_REPORT_PARENT_INVALID")
  if manifest.get("source_commit")!=a.candidate_sha: failures.append("V12_SOURCE_COMMIT_MISMATCH")
  changed=git(source,"diff","--name-only",V11_COMMIT,a.candidate_sha).splitlines()
  allowed=(".github/workflows/custoszv12-campaign-runtime.yml","build_custoszv12.py","custoszv12/",
           "packaging/systemd/custoszv12-recovery.service","tests/test_custoszv12_campaign_runtime.py")
  unexpected=[p for p in changed if not any(p==x or p.startswith(x) for x in allowed)]
  if unexpected: failures.append("OUT_OF_SCOPE_V12_SOURCE_CHANGE:"+",".join(unexpected))
  v11_diff=subprocess.run(["git","-C",str(source),"diff","--quiet",V11_COMMIT,a.candidate_sha,"--","custoszv11"])
  if v11_diff.returncode!=0: failures.append("V11_SOURCE_BASELINE_MUTATED")
  if len(re.findall(r"(?m)^##\s+C\d{2}\s*[—-]",contract.decode("utf-8")))!=26: failures.append("CONTRACT_CONDITION_COUNT_NOT_26")
  case_ids=set(re.findall(rb"MGL5-INF-\d{4}",program))
  expected={f"MGL5-INF-{i:04d}".encode() for i in range(1,1001)}
  if case_ids!=expected: failures.append("TRAINING_CASE_POPULATION_NOT_EXACTLY_1000")
  parent_embedded=z.read("custoszv12/data/CUSTOSZV11-CERTIFIED.pyz")
  if len(parent_embedded)!=V11_SIZE or sha(parent_embedded)!=V11_SHA: failures.append("V11_PARENT_NOT_BYTE_EXACT")
 finally: z.close()
 value={"schema":G22_SCHEMA,"status":"PASS" if not failures else "FAIL",
  "tested_scope_result":"PASS" if not failures else "FAIL","candidate_commit_sha":a.candidate_sha,
  "candidate_package_sha256":fsha(package),"candidate_package_size_bytes":package.stat().st_size,
  "trusted_workflow_sha":a.trusted_workflow_sha,"scope_sha256":fsha(trusted/"scripts/custoszv12_scope_policy.json"),
  "parent_v11_package_sha256":V11_SHA,"parent_v11_package_size_bytes":V11_SIZE,
  "condition_count":26,"training_case_count":1000,"changed_paths":changed,
  "failures":sorted(set(failures)),"operational_authorization":"NOT_GRANTED",
  "canonical_promotion":"NOT_AUTHORIZED","checked_at_utc":now()}
 write(Path(a.out),value); print(json.dumps(value,sort_keys=True,indent=2)); return 0 if not failures else 2

def g23(a):
 artifact=Path(a.candidate_dir).resolve(); source=Path(a.candidate_source).resolve()
 package=single(artifact,"CUSTOSZV12.pyz"); g22=read(Path(a.g22)); failures=[]
 if g22.get("tested_scope_result")!="PASS" or g22.get("candidate_package_sha256")!=fsha(package): failures.append("G22_NOT_PASS_OR_PACKAGE_MISMATCH")
 env={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"HOME":a.work_dir,"LANG":"C.UTF-8",
      "PYTHONNOUSERSITE":"1","PYTHONDONTWRITEBYTECODE":"1"}
 compile_run=subprocess.run([sys.executable,"-I","-m","compileall","-q","custoszv11","custoszv12","build_custoszv12.py"],
  cwd=source,env=env,capture_output=True,text=True,timeout=180)
 test_runner=(
  "import importlib.util,sys,unittest\\n"
  "from pathlib import Path\\n"
  "root=Path(sys.argv[1]).resolve()\\n"
  "sys.path.insert(0,str(root))\\n"
  "files=sorted((root/'tests').glob('test_custoszv12*.py'))\\n"
  "if not files: raise SystemExit('NO_INDEPENDENT_TEST_MODULES_DISCOVERED')\\n"
  "suite=unittest.TestSuite()\\n"
  "loader=unittest.defaultTestLoader\\n"
  "for index,path in enumerate(files):\\n"
  " spec=importlib.util.spec_from_file_location('_custoszv12_independent_test_'+str(index),path)\\n"
  " if spec is None or spec.loader is None: raise SystemExit('INDEPENDENT_TEST_MODULE_IMPORT_SPEC_INVALID:'+str(path))\\n"
  " module=importlib.util.module_from_spec(spec)\\n"
  " sys.modules[spec.name]=module\\n"
  " spec.loader.exec_module(module)\\n"
  " suite.addTests(loader.loadTestsFromModule(module))\\n"
  "result=unittest.TextTestRunner(verbosity=2).run(suite)\\n"
  "sys.exit(0 if result.wasSuccessful() else 1)\\n"
 )
 tests=subprocess.run([sys.executable,"-I","-c",test_runner,str(source)],
  cwd=source,env=env,capture_output=True,text=True,timeout=900)
 test_text=tests.stdout+tests.stderr
 m=re.search(r"Ran\s+(\d+)\s+tests?\s+in\s+",test_text)
 count=int(m.group(1)) if m else 0
 if compile_run.returncode!=0: failures.append("V12_COMPILE_FAILED")
 if tests.returncode!=0 or count<MIN_TESTS or not re.search(r"^\s*OK\s*$",test_text,re.M): failures.append("V12_INDEPENDENT_TESTS_FAILED_OR_INCOMPLETE")
 # Rebuild twice from the checked-out source using the exact embedded V11 parent materials.
 z,_=checked_zip(package)
 try:
  parent=z.read("custoszv12/data/CUSTOSZV11-CERTIFIED.pyz")
  cert=z.read("custoszv12/data/CUSTOSZV11_CERTIFICATE.json")
  g24=z.read("custoszv12/data/CUSTOSZV11_G24_ATTESTATION_VERIFICATION.json")
 finally: z.close()
 temp=Path(a.work_dir); temp.mkdir(parents=True,exist_ok=True); outputs=[]
 for n in (1,2):
  d=temp/f"v12-rebuild-{n}"; d.mkdir(parents=True,exist_ok=True)
  pp=d/"CUSTOSZV11.pyz"; cp=d/"CUSTOSZV11_CERTIFICATE.json"; gp=d/"G24_ATTESTATION_VERIFICATION.json"
  pp.write_bytes(parent); cp.write_bytes(cert); gp.write_bytes(g24)
  out=d/"CUSTOSZV12.pyz"; e=os.environ.copy(); e.update(env); e["CUSTOSZV12_SOURCE_COMMIT"]=a.candidate_sha
  build_runner=("import runpy,sys; from pathlib import Path; "
   "root=Path(sys.argv[1]).resolve(); args=sys.argv[2:]; sys.path.insert(0,str(root)); "
   "sys.argv=[str(root/'build_custoszv12.py'),*args]; "
   "runpy.run_path(str(root/'build_custoszv12.py'),run_name='__main__')")
  run=subprocess.run([sys.executable,"-I","-c",build_runner,str(source),
   "--v11-package",str(pp),"--v11-certificate",str(cp),
   "--v11-g24-verification",str(gp),"--output",str(out)],
   cwd=source,env=e,capture_output=True,text=True,timeout=900)
  if run.returncode!=0: failures.append(f"V12_REBUILD_{n}_FAILED")
  outputs.append(fsha(out) if out.is_file() else None)
 if outputs[0]!=fsha(package) or outputs[1]!=fsha(package) or outputs[0]!=outputs[1]:
  failures.append("V12_REPRODUCIBILITY_MISMATCH")
 cli=subprocess.run([sys.executable,str(package),"--version"],cwd=source,env=env,capture_output=True,text=True,timeout=60)
 if cli.returncode!=0 or "CUSTOSZV12" not in cli.stdout: failures.append("V12_CLI_VERSION_FAILED")
 value={"schema":G23_SCHEMA,"status":"PASS" if not failures else "FAIL",
  "tested_scope_result":"PASS" if not failures else "FAIL","candidate_commit_sha":a.candidate_sha,
  "candidate_package_sha256":fsha(package),"candidate_package_size_bytes":package.stat().st_size,
  "validator_identity":"CUSTOSZV12_G23_ISOLATED_RUNNER","compile_returncode":compile_run.returncode,
  "test_returncode":tests.returncode,"independent_test_count":count,"test_output_sha256":sha(test_text.encode()),
  "test_output_tail":test_text[-8000:],"rebuild_sha256":outputs,"reproducible":outputs[0]==outputs[1]==fsha(package),
  "production_dispatches_performed":False,"failures":sorted(set(failures)),
  "operational_authorization":"NOT_GRANTED","canonical_promotion":"NOT_AUTHORIZED","checked_at_utc":now()}
 write(Path(a.out),value); print(json.dumps(value,sort_keys=True,indent=2)); return 0 if not failures else 2

def g24(a):
 package=single(Path(a.candidate_dir).resolve(),"CUSTOSZV12.pyz")
 g22=read(Path(a.g22)); g23=read(Path(a.g23)); att=Path(a.g23_attestation_verification)
 failures=[]
 if g22.get("tested_scope_result")!="PASS" or g23.get("tested_scope_result")!="PASS": failures.append("G22_OR_G23_NOT_PASS")
 if g22.get("candidate_package_sha256")!=fsha(package) or g23.get("candidate_package_sha256")!=fsha(package): failures.append("EXACT_PACKAGE_DIGEST_DISAGREEMENT")
 if g22.get("candidate_commit_sha")!=a.candidate_sha or g23.get("candidate_commit_sha")!=a.candidate_sha: failures.append("EXACT_SOURCE_COMMIT_DISAGREEMENT")
 if not att.is_file() or not att.stat().st_size: failures.append("G23_ATTESTATION_VERIFICATION_MISSING")
 else:
  val=json.loads(att.read_text(encoding="utf-8"))
  if not isinstance(val,list) or len(val)!=1: failures.append("G23_ATTESTATION_SHAPE_INVALID")
  else:
   vr=val[0].get("verificationResult",{})
   subs=vr.get("statement",{}).get("subject",[])
   if not subs or subs[0].get("digest",{}).get("sha256")!=fsha(Path(a.g23)): failures.append("G23_ATTESTATION_SUBJECT_MISMATCH")
   if not vr.get("verifiedTimestamps"): failures.append("G23_REKOR_TIMESTAMP_MISSING")
 cert={"schema":G24_SCHEMA,"scope_id":"CUSTOSZV12_DURABLE_CAMPAIGN_ORCHESTRATION",
  "decision":"CERTIFIED_FOR_DECLARED_SOFTWARE_SCOPE" if not failures else "HOLD",
  "certification":"CERTIFIED_FOR_DECLARED_SCOPE" if not failures else "NOT_GRANTED",
  "package_scope_certified":not failures,"candidate_commit_sha":a.candidate_sha,
  "candidate_package_sha256":fsha(package),"candidate_package_size_bytes":package.stat().st_size,
  "parent_v11_package_sha256":V11_SHA,"parent_v11_package_size_bytes":V11_SIZE,
  "g22_record_sha256":fsha(Path(a.g22)),"g23_record_sha256":fsha(Path(a.g23)),
  "g23_attestation_verification_sha256":fsha(att) if att.is_file() else None,
  "condition_count":26,"training_case_count":1000,"independent_test_count":g23.get("independent_test_count"),
  "v11_certificate_propagation":False,"operational_authorization":"NOT_GRANTED",
  "canonical_promotion":"NOT_AUTHORIZED","full_product_release_eligible":False,
  "production_dispatches_performed":False,"failures":sorted(set(failures)),"issued_at_utc":now()}
 write(Path(a.out),cert); print(json.dumps(cert,sort_keys=True,indent=2)); return 0 if not failures else 2

def main():
 p=argparse.ArgumentParser(); s=p.add_subparsers(dest="command",required=True)
 for cmd,fields in {
  "g22":("candidate_dir","candidate_source","trusted_source","candidate_sha","trusted_workflow_sha","out"),
  "g23":("candidate_dir","candidate_source","candidate_sha","g22","work_dir","out"),
  "g24":("candidate_dir","candidate_sha","g22","g23","g23_attestation_verification","out")}.items():
  q=s.add_parser(cmd)
  for f in fields: q.add_argument("--"+f.replace("_","-"),required=True)
 a=p.parse_args()
 return {"g22":g22,"g23":g23,"g24":g24}[a.command](a)
if __name__=="__main__": raise SystemExit(main())
