#!/usr/bin/env python3
"""Assemble the final hash-sealed G24 certification package from verified evidence."""
from __future__ import annotations
import argparse,hashlib,json,shutil,tarfile
from pathlib import Path
from datetime import datetime,timezone

REQUIRED=[
 "BUILD_MANIFEST.json","DEPENDENCY_MANIFEST.json","MODEL_MANIFEST.json","INSTALLATION_REPORT.json",
 "DEBIAN_13_TEST_REPORT.json","KDE_WAYLAND_TEST_REPORT.json","FUNCTIONAL_TEST_REPORT.json",
 "SMOKE_TEST_REPORT.json","CODE_QUALITY_REPORT.json","DEBUGGING_AND_REPAIR_REPORT.json",
 "ROOT_CAUSE_AND_REPAIR_LOG.json","NON_REGRESSION_REPORT.json","PAYLOAD_PARITY_REPORT.json",
 "METAGENTE_LUNA_INTEGRATION_REPORT.json","PIPER_CONFIGURATION_REPORT.json","PERSISTENT_TASKS_REPORT.json",
 "VOICE_CALL_CONTINUITY_REPORT.json","MULTI_SESSION_REPORT.json","TASK_QUEUE_REPORT.json",
 "TASK_STOP_RESUME_REPORT.json","RESOURCE_BUDGET_REPORT.json"]
def sha(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
 return h.hexdigest()
def load(p):return json.loads(p.read_text(encoding="utf-8"))
def write(p,d):
 p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d,sort_keys=True,indent=2,ensure_ascii=False)+"\n")
def main():
 ap=argparse.ArgumentParser()
 for name in ["evidence-root","g23-report","g23-verdict","g23-evidence-validation","g23-matrix","g23-attestation",
              "g23-recheck","g23-recheck-verdict","g23-recheck-evidence-validation","g23-recheck-matrix",
              "g24-certification","g24-attestation","output-dir"]:
  ap.add_argument("--"+name,required=True,type=Path)
 ap.add_argument("--g24-revalidation-dir",required=True,type=Path)
 a=ap.parse_args();E=a.evidence_root.resolve();O=a.output_dir.resolve()
 cert=load(a.g24_certification);g23=load(a.g23_report);verdict=load(a.g23_verdict)
 if cert.get("decision")!="PASS" or cert.get("certification_issued") is not True or cert.get("release_authorized") is not True:
  raise SystemExit("G24_CERTIFICATION_NOT_ISSUED")
 if cert.get("activation_authorized") is not False:raise SystemExit("ACTIVATION_MUST_REMAIN_FALSE")
 g23ev=load(a.g23_evidence_validation);recheck_verdict=load(a.g23_recheck_verdict);recheck_ev=load(a.g23_recheck_evidence_validation)
 if g23.get("decision")!="PASS" or verdict.get("decision")!="PASS" or g23ev.get("decision")!="PASS":raise SystemExit("G23_NOT_PASS")
 if recheck_verdict.get("decision")!="PASS" or recheck_verdict.get("passed_gate_count")!=24 or recheck_ev.get("decision")!="PASS":
  raise SystemExit("G24_RECHECK_EVIDENCE_NOT_PASS")
 if sha(a.g23_verdict)!=cert.get("g23_verdict_sha256") or sha(a.g23_evidence_validation)!=cert.get("g23_evidence_validation_sha256"):
  raise SystemExit("ORIGINAL_G23_EVIDENCE_BINDING_MISMATCH")
 if cert.get("candidate_sha")!=g23.get("candidate_sha"):raise SystemExit("CANDIDATE_SHA_MISMATCH")
 if cert.get("artifact_identity")!=g23.get("artifact_identity"):raise SystemExit("CERTIFIED_ARTIFACT_IDENTITY_MISMATCH")
 if sha(a.g23_matrix)!=g23.get("trusted_matrix_sha256"):raise SystemExit("ORIGINAL_G23_MATRIX_BINDING_MISMATCH")
 if sha(a.g23_recheck_matrix)!=cert.get("trusted_matrix_sha256"):raise SystemExit("G24_RECHECK_MATRIX_BINDING_MISMATCH")
 if sha(a.g23_report)!=cert.get("g23_report_file_sha256"):raise SystemExit("G23_REPORT_FILE_BINDING_MISMATCH")
 if sha(a.g23_recheck)!=cert.get("g23_recheck_report_file_sha256"):raise SystemExit("G23_RECHECK_REPORT_FILE_BINDING_MISMATCH")
 if cert.get("g23_attested_subject_sha256")!=cert.get("g23_report_file_sha256"):
  raise SystemExit("G23_ATTESTED_SUBJECT_BINDING_MISMATCH")
 if O.exists():shutil.rmtree(O)
 O.mkdir(parents=True)
 # Required root-level reports are copied from the G23 independent evidence outputs.
 for name in REQUIRED:
  src=E/"reports"/name
  if not src.is_file():raise SystemExit("REQUIRED_REPORT_MISSING:"+name)
  d=load(src)
  expected="VERIFIED" if name=="MODEL_MANIFEST.json" else "PASS"
  if d.get("status")!=expected:raise SystemExit("REQUIRED_REPORT_NOT_"+expected+":"+name)
  shutil.copy2(src,O/name)
 # Exact release artifacts remain separate from the reports and are included in evidence.
 shutil.copy2(a.g24_certification,O/"G24_CERTIFICATION.json")
 # G24 evidence includes the complete G23 evidence bundle and all independent certification chain records.
 ev=O/"G24_EVIDENCE";ev.mkdir()
 shutil.copytree(E,ev/"G23_EVIDENCE")
 g24_revalidation=a.g24_revalidation_dir.resolve()
 if not g24_revalidation.is_dir():
  raise SystemExit("G24_REVALIDATION_EVIDENCE_MISSING")
 if not (g24_revalidation/"G23_REVALIDATION.xml").is_file() or not (g24_revalidation/"pytest.log").is_file():
  raise SystemExit("G24_REVALIDATION_JUNIT_OR_LOG_MISSING")
 shutil.copytree(g24_revalidation,ev/"G24_REVALIDATION")
 for src,name in [
  (a.g23_report,"G23_REPORT.json"),(a.g23_verdict,"G23_VERDICT.json"),
  (a.g23_evidence_validation,"G23_EVIDENCE_VALIDATION.json"),
  (a.g23_matrix,"G23_MATRIX.json"),(a.g23_attestation,"G23_ATTESTATION_VERIFICATION.json"),
  (a.g23_recheck,"G23_RECHECK_REPORT.json"),(a.g23_recheck_verdict,"G23_RECHECK_VERDICT.json"),
  (a.g23_recheck_evidence_validation,"G23_RECHECK_EVIDENCE_VALIDATION.json"),
  (a.g23_recheck_matrix,"G23_RECHECK_MATRIX.json"),
  (a.g24_attestation,"G24_ATTESTATION_VERIFICATION.json"),
  (a.g24_certification,"G24_CERTIFICATION.json")]:
  shutil.copy2(src,ev/name)
 art=ev/"artifacts";art.mkdir()
 for n in ["LOUKSNA.deb","LOUKSNA.sh","payload.tar.gz","CANONICAL_PAYLOAD_MANIFEST.json","C25_SOURCE_SNAPSHOT.tar.gz"]:
  src=E/"artifacts"/n
  if not src.is_file():raise SystemExit("CERTIFIED_ARTIFACT_MISSING:"+n)
  shutil.copy2(src,art/n)
 # Recompute and cross-check the three release-critical hashes.
 identity=cert["artifact_identity"]
 for name,key in [("LOUKSNA.deb","deb_sha256"),("LOUKSNA.sh","shell_sha256"),("payload.tar.gz","payload_sha256")]:
  if sha(art/name)!=identity[key]:raise SystemExit("FINAL_ARTIFACT_HASH_MISMATCH:"+name)
 # Manifest covers every package file except itself and checksum indexes.
 entries=[]
 for p in sorted(O.rglob("*")):
  if p.is_file() and p.name not in {"CERTIFICATION_MANIFEST.json","CERTIFICATION_SHA256SUMS","SHA256SUMS"}:
   entries.append({"path":str(p.relative_to(O)),"bytes":p.stat().st_size,"sha256":sha(p)})
 manifest={"schema":"LOUKSNA_GLOBAL_CERTIFICATION_MANIFEST/2.0","candidate_sha":cert["candidate_sha"],
  "branch":cert["branch"],"certification_sha256":sha(O/"G24_CERTIFICATION.json"),
  "g23_report_sha256":cert["g23_report_sha256"],"g23_report_file_sha256":cert["g23_report_file_sha256"],
  "g23_recheck_report_file_sha256":cert["g23_recheck_report_file_sha256"],"artifact_identity":identity,
  "file_count":len(entries),"total_bytes":sum(x["bytes"] for x in entries),"files":entries,
  "created_at_utc":datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")}
 write(O/"CERTIFICATION_MANIFEST.json",manifest)
 # Certification-specific checksum index.
 cert_names=["G24_CERTIFICATION.json","CERTIFICATION_MANIFEST.json"]+REQUIRED
 cert_names += ["G24_EVIDENCE/G23_REPORT.json","G24_EVIDENCE/G23_VERDICT.json","G24_EVIDENCE/G23_MATRIX.json",
                "G24_EVIDENCE/G23_ATTESTATION_VERIFICATION.json","G24_EVIDENCE/G23_EVIDENCE_VALIDATION.json",
                "G24_EVIDENCE/G23_RECHECK_REPORT.json","G24_EVIDENCE/G23_RECHECK_VERDICT.json",
                "G24_EVIDENCE/G23_RECHECK_EVIDENCE_VALIDATION.json","G24_EVIDENCE/G23_RECHECK_MATRIX.json",
                "G24_EVIDENCE/G24_ATTESTATION_VERIFICATION.json",
  "G24_EVIDENCE/G24_REVALIDATION/G23_REVALIDATION.xml","G24_EVIDENCE/G24_REVALIDATION/pytest.log"]
 lines=[]
 for n in sorted(set(cert_names)):
  p=O/n
  if p.is_file():lines.append(f"{sha(p)}  {n}")
 (O/"CERTIFICATION_SHA256SUMS").write_text("\n".join(lines)+"\n")
 all_lines=[]
 for p in sorted(O.rglob("*")):
  if p.is_file() and p.name!="SHA256SUMS":
   all_lines.append(f"{sha(p)}  {p.relative_to(O)}")
 (O/"SHA256SUMS").write_text("\n".join(all_lines)+"\n")
 # Verify every entry in the certification manifest and the complete checksum list.
 for item in entries:
  p=O/item["path"]
  if not p.is_file() or sha(p)!=item["sha256"] or p.stat().st_size!=item["bytes"]:
   raise SystemExit("CERTIFICATION_MANIFEST_RECHECK_FAILED:"+item["path"])
 bundle=O.parent/"LOUKSNA_GLOBAL_CERTIFICATION.tar.gz"
 with tarfile.open(bundle,"w:gz",compresslevel=6) as tf:tf.add(O,arcname="LOUKSNA_GLOBAL_CERTIFICATION")
 print(json.dumps({"decision":"PASS","candidate_sha":cert["candidate_sha"],"certification_sha256":sha(O/"G24_CERTIFICATION.json"),
                   "deb_sha256":sha(art/"LOUKSNA.deb"),"shell_sha256":sha(art/"LOUKSNA.sh"),
                   "payload_sha256":sha(art/"payload.tar.gz"),"manifest_file_count":len(entries),
                   "package":str(O),"bundle":str(bundle),"bundle_sha256":sha(bundle)},sort_keys=True))
if __name__=="__main__":main()
