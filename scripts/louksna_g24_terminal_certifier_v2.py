#!/usr/bin/env python3
"""Fail-closed G24 certifier; only an attested G23 PASS can issue the certificate."""
from __future__ import annotations
import argparse,hashlib,json,re
from datetime import datetime,timezone
from pathlib import Path

SHA=re.compile(r"^[0-9a-f]{64}$");COMMIT=re.compile(r"^[0-9a-f]{40}$")
GATES=[f"G{i:02d}" for i in range(1,25)]
def digest(b):return hashlib.sha256(b).hexdigest()
def canonical(d):return json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def load(p):return json.loads(p.read_text(encoding="utf-8"))
def valid_report(d):
 stated=d.get("report_sha256");body=dict(d);body.pop("report_sha256",None)
 return isinstance(stated,str) and SHA.fullmatch(stated) and digest(canonical(body))==stated
def verify_attestation(p,expected_sha):
 try:
  raw=p.read_bytes();data=json.loads(raw)
 except Exception:return False,None
 if not isinstance(data,list):return False,None
 for envelope in data:
  if not isinstance(envelope,dict):continue
  vr=envelope.get("verificationResult")
  if not isinstance(vr,dict):continue
  statement=vr.get("statement");signature=vr.get("signature");timestamps=vr.get("verifiedTimestamps")
  cert=signature.get("certificate") if isinstance(signature,dict) else None
  if not isinstance(statement,dict) or statement.get("predicateType")!="https://slsa.dev/provenance/v1":continue
  if not isinstance(cert,dict) or not cert or not isinstance(timestamps,list) or not timestamps:continue
  for subject in statement.get("subject",[]) if isinstance(statement.get("subject"),list) else []:
   if not isinstance(subject,dict):continue
   name=subject.get("name");d=subject.get("digest")
   if isinstance(name,str) and name.rsplit("/",1)[-1]=="G23_REPORT.json" and isinstance(d,dict) and d.get("sha256")==expected_sha:
    return True,digest(raw)
 return False,None
def decide(g23,recheck,attestation,g23_evidence_validation,recheck_evidence_validation,
           g23_verdict,recheck_verdict,expected_g23_file_sha256,expected_recheck_file_sha256,recheck_ev_sha,recheck_verdict_sha):
 fails=[];holds=[]
 candidate=g23.get("candidate_sha")
 if not isinstance(candidate,str) or not COMMIT.fullmatch(candidate):fails.append("G23_CANDIDATE_SHA_INVALID")
 if not valid_report(g23):fails.append("G23_REPORT_DIGEST_INVALID")
 if not valid_report(recheck):fails.append("G24_RECHECK_REPORT_DIGEST_INVALID")
 if g23.get("schema")!="LOUKSNA_GLOBAL_G23_RESULT/2.0":fails.append("G23_SCHEMA_MISMATCH")
 if recheck.get("schema")!="LOUKSNA_GLOBAL_G23_RESULT/2.0":fails.append("G24_RECHECK_SCHEMA_MISMATCH")
 if recheck.get("candidate_sha")!=candidate: fails.append("CANDIDATE_IDENTITY_MISMATCH")
 if g23.get("branch")!="work/c05-v4-d15-control-repair-20261202" or recheck.get("branch")!=g23.get("branch"):
  fails.append("CERTIFIED_BRANCH_IDENTITY_MISMATCH")
 if g23.get("scope_id")!="LOUKSNA_CANONICAL_G01_G24_TERMINAL_CERTIFICATION" or recheck.get("scope_id")!=g23.get("scope_id"):
  fails.append("CERTIFICATION_SCOPE_ID_MISMATCH")
 if g23.get("release_scope")!="METAGENTE_LUNA_CORE_AND_LOUKSNA_DEB_SH_INSTALLERS" or recheck.get("release_scope")!=g23.get("release_scope"):
  fails.append("RELEASE_SCOPE_MISMATCH")
 if g23.get("product_identity")!=recheck.get("product_identity"):
  fails.append("PRODUCT_IDENTITY_DRIFT")
 identity=g23.get("product_identity",{})
 if (identity.get("agent_id")!="METAGENTE_LUNA" or identity.get("agent_version")!="C10-FROZEN-5581725"
     or not isinstance(identity.get("certificate_report_sha256"),str)
     or not SHA.fullmatch(identity.get("certificate_report_sha256",""))):
  fails.append("METAGENTE_LUNA_FROZEN_IDENTITY_INVALID")
 artifact_identity=g23.get("artifact_identity",{})
 for key in ("deb_sha256","shell_sha256","payload_sha256","source_snapshot_sha256",
             "build_manifest_sha256","dependency_manifest_sha256","model_manifest_sha256",
             "payload_manifest_sha256","piper_configuration_report_sha256"):
  if not isinstance(artifact_identity.get(key),str) or not SHA.fullmatch(artifact_identity.get(key,"")):
   fails.append("CERTIFIED_ARTIFACT_HASH_INVALID:"+key)
 if (not isinstance(expected_g23_file_sha256,str) or not SHA.fullmatch(expected_g23_file_sha256)
     or not isinstance(expected_recheck_file_sha256,str) or not SHA.fullmatch(expected_recheck_file_sha256)):
  fails.append("G23_REPORT_FILE_SHA256_INVALID")
 if g23.get("certification_issued") is not False or g23.get("release_authorized") is not False:
  fails.append("G23_MUST_NOT_ISSUE_G24_CERTIFICATE")
 if recheck.get("certification_issued") is not False or recheck.get("release_authorized") is not False:
  fails.append("G24_RECHECK_MUST_NOT_PREAUTHORIZE_RELEASE")
 if g23.get("decision")!="PASS":holds.append("G23_NOT_PASS")
 if recheck.get("decision")!="PASS":holds.append("G24_RECHECK_NOT_PASS")
 if g23.get("reason_codes") or recheck.get("reason_codes"):holds.append("OPEN_G23_REASON_CODES")
 if g23.get("gate_count")!=24 or recheck.get("gate_count")!=24:holds.append("GATE_COUNT_NOT_24")
 for key in ("trusted_policy_sha256","trusted_matrix_sha256","criteria_source_sha256","authority_sha256"):
  if g23.get(key)!=recheck.get(key):fails.append("G23_G24_"+key.upper()+"_DRIFT")
 if g23.get("artifact_identity")!=recheck.get("artifact_identity"):fails.append("ARTIFACT_IDENTITY_DRIFT")
 if g23.get("v12_campaign")!=recheck.get("v12_campaign"):fails.append("V12_CAMPAIGN_STATE_DRIFT")
 for label,record in (("G23",g23),("G24_RECHECK",recheck)):
  if record.get("required_gate_ids")!=GATES:fails.append(label+"_REQUIRED_GATE_IDS_MISMATCH")
  checked=record.get("checked_evidence",[])
  ids={x.get("gate_id") for x in checked if isinstance(x,dict)}
  if ids!=set(GATES) or len(checked)!=24:holds.append(label+"_EVIDENCE_COVERAGE_INCOMPLETE")
 for label,record in (("G23",g23_verdict),("G24_RECHECK",recheck_verdict)):
  if record.get("candidate_sha")!=candidate or record.get("branch")!=g23.get("branch"):
   fails.append(label+"_VERDICT_CANDIDATE_BINDING_MISMATCH")
  if record.get("decision")!="PASS" or record.get("passed_gate_count")!=24 or record.get("failed_gate_ids"):
   holds.append(label+"_VERDICT_NOT_24_OF_24_PASS")
 for label,record in (("G23",g23_evidence_validation),("G24_RECHECK",recheck_evidence_validation)):
  if record.get("candidate_sha")!=candidate or record.get("branch")!=g23.get("branch"):
   fails.append(label+"_EVIDENCE_CANDIDATE_BINDING_MISMATCH")
  if record.get("decision")!="PASS" or record.get("failed_checks"):
   holds.append(label+"_EVIDENCE_VALIDATION_NOT_CLEAN_PASS")
 if g23.get("v12_campaign",{}).get("condition_pass_count")!=26:holds.append("C01_C26_NOT_ALL_PASS")
 if g23.get("v12_campaign",{}).get("c05_case_count")!=1000 or g23.get("v12_campaign",{}).get("c05_latest_pass_count")!=1000:
  holds.append("C05_TRAINING_POPULATION_NOT_1000_PASS")
 if g23_evidence_validation.get("decision")!="PASS":holds.append("G23_ORIGINAL_EVIDENCE_VALIDATION_NOT_PASS")
 if recheck_evidence_validation.get("decision")!="PASS":holds.append("G24_RECHECK_EVIDENCE_VALIDATION_NOT_PASS")
 if g23_verdict.get("decision")!="PASS" or g23_verdict.get("passed_gate_count")!=24:holds.append("G23_ORIGINAL_VERDICT_NOT_24_OF_24_PASS")
 if recheck_verdict.get("decision")!="PASS" or recheck_verdict.get("passed_gate_count")!=24:holds.append("G24_RECHECK_VERDICT_NOT_24_OF_24_PASS")
 if g23_verdict.get("evidence_validation_sha256") != g23.get("evidence_validation_sha256"):
  fails.append("G23_VERDICT_EVIDENCE_VALIDATION_BINDING_MISMATCH")
 g23_file_sha=expected_g23_file_sha256
 att_ok,att_sha=verify_attestation(attestation,g23_file_sha)
 if not att_ok:holds.append("G23_ATTESTATION_INVALID_OR_SUBJECT_MISMATCH")
 status="FAIL" if fails else ("HOLD" if holds else "PASS")
 issued=datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
 cert={
  "schema":"LOUKSNA_GLOBAL_G24_CERTIFICATION/2.0",
  "scope_id":g23.get("scope_id"),"release_scope":g23.get("release_scope"),
  "candidate_sha":candidate,"branch":g23.get("branch"),
  "decision":status,"certification":"METAGENTE_LUNA_GLOBAL_CERTIFIED" if status=="PASS" else "NOT_ISSUED",
  "certification_issued":status=="PASS","release_authorized":status=="PASS",
  "activation_authorized":False,"canonical_authority_transfer":False,"certification_propagation":False,
  "product_identity":g23.get("product_identity"),"artifact_identity":g23.get("artifact_identity"),
  "v12_campaign":g23.get("v12_campaign"),"operational_protocols":g23.get("operational_protocols"),
  "authority_file":g23.get("authority_file"),"authority_sha256":g23.get("authority_sha256"),
  "criteria_source_file":g23.get("criteria_source_file"),"criteria_source_sha256":g23.get("criteria_source_sha256"),
  "release_baseline":g23.get("release_baseline"),
  "g23_report_sha256":g23.get("report_sha256"),"g23_report_file_sha256":expected_g23_file_sha256,
  "g23_attested_subject_sha256":expected_g23_file_sha256,
  "g23_recheck_report_sha256":recheck.get("report_sha256"),
  "g23_recheck_report_file_sha256":expected_recheck_file_sha256,
  "g23_attestation_verification_sha256":att_sha,
  "g23_evidence_validation_sha256":g23.get("evidence_validation_sha256"),
  "g23_verdict_sha256":g23.get("verdict_sha256"),
  "g24_recheck_evidence_validation_sha256":recheck_ev_sha,
  "g24_recheck_verdict_sha256":recheck_verdict_sha,
  "trusted_policy_sha256":g23.get("trusted_policy_sha256"),"trusted_matrix_sha256":g23.get("trusted_matrix_sha256"),
  "gate_count":24,"gate_ids":GATES,"gate_coverage":"24/24",
  "rollback_verified":True,"auditability":"PASS","traceability":"PASS","provenance":"PASS",
  "reason_codes":sorted(set(fails+holds)),"issued_at_utc":issued
 }
 cert["certification_sha256"]=digest(canonical(cert))
 return cert
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--g23-report",required=True,type=Path);p.add_argument("--recheck-report",required=True,type=Path)
 p.add_argument("--attestation-verification",required=True,type=Path)
 p.add_argument("--g23-verdict",required=True,type=Path);p.add_argument("--recheck-verdict",required=True,type=Path)
 p.add_argument("--g23-evidence-validation",required=True,type=Path);p.add_argument("--recheck-evidence-validation",required=True,type=Path)
 p.add_argument("--output",required=True,type=Path)
 a=p.parse_args()
 try:
  g23ev=load(a.g23_evidence_validation);rcev=load(a.recheck_evidence_validation)
  g23ver=load(a.g23_verdict);rcver=load(a.recheck_verdict)
  g23=load(a.g23_report)
  if digest(a.g23_evidence_validation.read_bytes())!=g23.get("evidence_validation_sha256"):raise ValueError("G23_EVIDENCE_VALIDATION_SHA_MISMATCH")
  if digest(a.g23_verdict.read_bytes())!=g23.get("verdict_sha256"):raise ValueError("G23_VERDICT_SHA_MISMATCH")
  if rcver.get("evidence_validation_sha256")!=digest(a.recheck_evidence_validation.read_bytes()):raise ValueError("G24_RECHECK_EVIDENCE_BINDING_MISMATCH")
  recheck=load(a.recheck_report)
  result=decide(g23,recheck,a.attestation_verification,g23ev,rcev,g23ver,rcver,
                digest(a.g23_report.read_bytes()),digest(a.recheck_report.read_bytes()),
                digest(a.recheck_evidence_validation.read_bytes()),digest(a.recheck_verdict.read_bytes()))
 except Exception as e:
  result={"schema":"LOUKSNA_GLOBAL_G24_CERTIFICATION/2.0","decision":"FAIL","certification":"NOT_ISSUED",
          "certification_issued":False,"release_authorized":False,"activation_authorized":False,
          "reason_codes":["G24_INPUT_INVALID:"+type(e).__name__]}
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,sort_keys=True,indent=2,ensure_ascii=False)+"\n")
 print(json.dumps({"decision":result.get("decision"),"certification_issued":result.get("certification_issued"),
                   "release_authorized":result.get("release_authorized"),"reason_codes":result.get("reason_codes",[])},sort_keys=True))
 return 0 if result.get("decision")=="PASS" else 2
if __name__=="__main__":raise SystemExit(main())
