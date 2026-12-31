#!/usr/bin/env python3
"""Fail-closed G23 evidence ledger v2.

The criteria source is a release-scoped matrix derived from the current
executive order. Operational protocols and Louksna.md remain separately
hash-pinned; this validator never opens any other baseline document.
"""
from __future__ import annotations
import argparse, hashlib, json, re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

GATE_IDS=[f"G{i:02d}" for i in range(1,25)]
SHA=re.compile(r"^[0-9a-f]{64}$")
COMMIT=re.compile(r"^[0-9a-f]{40}$")

def sha_bytes(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def sha_file(p:Path)->str:
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
 return h.hexdigest()
def canonical(v:dict[str,Any])->bytes:
 return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def load(p:Path)->dict[str,Any]:
 v=json.loads(p.read_text(encoding="utf-8"))
 if not isinstance(v,dict):raise ValueError("JSON_ROOT_NOT_OBJECT:"+str(p))
 return v
def safe_file(root:Path,rel:Any)->Path|None:
 if not isinstance(rel,str) or not rel.strip():return None
 p=(root/rel).resolve()
 try:p.relative_to(root.resolve())
 except ValueError:return None
 return p if p.is_file() else None

def validate(candidate:Path,trusted:Path,policy_path:Path,matrix_path:Path,candidate_sha:str,branch:str)->dict[str,Any]:
 holds=[];fails=[];checked=[]
 criteria_digest=None;authority_digest=None
 if not COMMIT.fullmatch(candidate_sha):fails.append("CANDIDATE_SHA_INVALID")
 try:policy=load(policy_path);matrix=load(matrix_path)
 except Exception as e:
  return {"schema":"LOUKSNA_GLOBAL_G23_RESULT/2.0","decision":"FAIL","candidate_sha":candidate_sha,"reason_codes":["POLICY_MATRIX_UNREADABLE:"+type(e).__name__],"checked_evidence":[]}
 if policy.get("schema")!="LOUKSNA_GLOBAL_SCOPE_POLICY/2.0":fails.append("POLICY_SCHEMA_MISMATCH")
 if policy.get("scope_id")!="LOUKSNA_CANONICAL_G01_G24_TERMINAL_CERTIFICATION":fails.append("SCOPE_IDENTITY_MISMATCH")
 if policy.get("canonical_gate_ids")!=GATE_IDS:fails.append("POLICY_GATE_IDS_MISMATCH")
 if policy.get("candidate_branch")!=branch:fails.append("CANDIDATE_BRANCH_MISMATCH")
 if matrix.get("schema")!="LOUKSNA_CANONICAL_GATE_MATRIX/2.0":fails.append("MATRIX_SCHEMA_MISMATCH")
 criteria_name=policy.get("criteria_source_file")
 criteria_trusted=safe_file(trusted,criteria_name)
 expected_criteria=policy.get("criteria_source_sha256")
 if criteria_trusted is None:holds.append("G23_TRUSTED_CRITERIA_SOURCE_ABSENT")
 else:
  tb=criteria_trusted.read_bytes()
  criteria_digest=sha_bytes(tb)
  if isinstance(expected_criteria,str) and SHA.fullmatch(expected_criteria):
   if criteria_digest!=expected_criteria:fails.append("G23_CRITERIA_SOURCE_SHA256_MISMATCH")
  else:holds.append("G23_CRITERIA_SOURCE_SHA256_NOT_PINNED")
 if matrix.get("source_of_truth")!=criteria_name:fails.append("MATRIX_NOT_BOUND_TO_G23_CRITERIA_SOURCE")
 if criteria_digest and matrix.get("source_sha256")!=criteria_digest:fails.append("MATRIX_CRITERIA_SOURCE_DIGEST_MISMATCH")
 authority_name=policy.get("authority_file")
 authority_candidate=safe_file(candidate,authority_name)
 authority_trusted=safe_file(trusted,authority_name)
 expected_authority=policy.get("authority_sha256")
 if authority_candidate is None or authority_trusted is None:holds.append("CANONICAL_AUTHORITY_ABSENT")
 else:
  ab=authority_candidate.read_bytes();authority_digest=sha_bytes(ab)
  if ab!=authority_trusted.read_bytes():fails.append("CANONICAL_AUTHORITY_BYTES_MISMATCH")
  if not isinstance(expected_authority,str) or not SHA.fullmatch(expected_authority):holds.append("CANONICAL_AUTHORITY_SHA_NOT_PINNED")
  elif authority_digest!=expected_authority:fails.append("CANONICAL_AUTHORITY_SHA_MISMATCH")
 gates=matrix.get("gates")
 if not isinstance(gates,list):fails.append("MATRIX_GATES_NOT_LIST");gates=[]
 ids=[g.get("gate_id") if isinstance(g,dict) else None for g in gates]
 if ids!=GATE_IDS:fails.append("MATRIX_GATE_COVERAGE_NOT_EXACT_G01_G24")
 for gid,gate in zip(GATE_IDS,gates):
  if not isinstance(gate,dict):holds.append(gid+":GATE_ENTRY_INVALID");continue
  if gate.get("gate_id")!=gid:fails.append(gid+":GATE_IDENTITY_MISMATCH");continue
  criterion=gate.get("acceptance_predicate");source=gate.get("criterion_source_path")
  start=gate.get("criterion_start_line");end=gate.get("criterion_end_line");expected=gate.get("criterion_sha256")
  sf=safe_file(trusted,source)
  if (not isinstance(criterion,str) or not criterion.strip() or sf is None or
      isinstance(start,bool) or not isinstance(start,int) or start<1 or
      isinstance(end,bool) or not isinstance(end,int) or end<start or
      not isinstance(expected,str) or not SHA.fullmatch(expected)):
   holds.append(gid+":CRITERION_SOURCE_INCOMPLETE")
  else:
   lines=sf.read_text(encoding="utf-8").splitlines()
   if end>len(lines):fails.append(gid+":CRITERION_RANGE_OUT_OF_BOUNDS")
   else:
    excerpt="\n".join(lines[start-1:end]);actual=sha_bytes((excerpt+"\n").encode())
    if actual!=expected:fails.append(gid+":CRITERION_HASH_MISMATCH")
    if criterion!=excerpt.strip():fails.append(gid+":CRITERION_TEXT_MISMATCH")
    if source!=criteria_name:fails.append(gid+":CRITERION_NOT_FROM_G23_CRITERIA_SOURCE")
  if gate.get("status")!="PASS":holds.append(gid+":GATE_NOT_PASS")
  ev=gate.get("evidence")
  if not isinstance(ev,list) or not ev:holds.append(gid+":EVIDENCE_MISSING");continue
  for i,item in enumerate(ev):
   if not isinstance(item,dict):holds.append(gid+f":EVIDENCE_{i}_INVALID");continue
   ef=safe_file(candidate,item.get("path"));want=item.get("sha256")
   if ef is None or not isinstance(want,str) or not SHA.fullmatch(want):holds.append(gid+f":EVIDENCE_{i}_UNBOUND");continue
   got=sha_file(ef)
   if got!=want:fails.append(gid+f":EVIDENCE_{i}_HASH_MISMATCH");continue
   if item.get("result")!="PASS":holds.append(gid+f":EVIDENCE_{i}_NOT_PASS");continue
   evdoc=load(ef)
   if evdoc.get("gate_id")!=gid or evdoc.get("status")!="PASS":fails.append(gid+f":EVIDENCE_{i}_CONTENT_MISMATCH");continue
   if gid=="G14":
    if evdoc.get("applicability")!="NOT_APPLICABLE" or evdoc.get("applicability_verified") is not True:
     holds.append("G14:RELEASE_SCOPE_EXCLUSION_NOT_PROVEN");continue
    scope_refs=[x for x in evdoc.get("evidence_refs",[]) if str(x.get("path","")).endswith("G14_SCOPE_REPORT.json")]
    if not scope_refs:holds.append("G14:SCOPE_REPORT_REFERENCE_MISSING");continue
    scope_file=safe_file(candidate,scope_refs[0].get("path"))
    if scope_file is None:holds.append("G14:SCOPE_REPORT_MISSING");continue
    scope=load(scope_file)
    if scope.get("decision")!="NOT_APPLICABLE_TO_RELEASE_SCOPE" or scope.get("canonical_gate_status_preserved")!="PENDING" or scope.get("no_dictionary_capability_or_corpus") is not True:
     holds.append("G14:SCOPE_PROOF_INVALID");continue
   if gid=="G15":
    if evdoc.get("applicability") is not None:
     fails.append("G15:INCORRECTLY_RECLASSIFIED_NOT_APPLICABLE");continue
    g15_refs=[x for x in evdoc.get("evidence_refs",[]) if str(x.get("path","")).endswith("G15_HERMENEUTIC_NON_REGRESSION_REPORT.json")]
    if not g15_refs:holds.append("G15:NON_REGRESSION_REPORT_REFERENCE_MISSING");continue
    g15_file=safe_file(candidate,g15_refs[0].get("path"))
    if g15_file is None:holds.append("G15:NON_REGRESSION_REPORT_MISSING");continue
    g15=load(g15_file)
    if g15.get("status")!="PASS" or g15.get("tests_passed")!=6 or g15.get("canonical_status_preserved")!="PASS_WITH_COUNT_LIMITATION" or g15.get("no_doctrinal_conclusion") is not True:
     holds.append("G15:NON_REGRESSION_PROOF_INVALID");continue
   checked.append({"gate_id":gid,"path":item["path"],"sha256":got,"result":"PASS"})
 decision="FAIL" if fails else ("HOLD" if holds else "PASS")
 report={
  "schema":"LOUKSNA_GLOBAL_G23_RESULT/2.0","scope_id":policy.get("scope_id"),
  "candidate_sha":candidate_sha,"branch":branch,
  "trusted_policy_sha256":sha_file(policy_path),"trusted_matrix_sha256":sha_file(matrix_path),
  "criteria_source_file":criteria_name,"criteria_source_sha256":criteria_digest,
  "authority_file":authority_name,"authority_sha256":authority_digest,
  "decision":decision,"certification_issued":False,
  "reason_codes":sorted(set(fails+holds)),"checked_evidence":checked,
  "gate_count":len(gates),"required_gate_ids":GATE_IDS,
  "issued_at_utc":datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
 }
 report["report_sha256"]=sha_bytes(canonical(report))
 return report

def main()->int:
 p=argparse.ArgumentParser()
 p.add_argument("--candidate-root",required=True,type=Path);p.add_argument("--trusted-root",required=True,type=Path)
 p.add_argument("--policy",required=True,type=Path);p.add_argument("--matrix",required=True,type=Path)
 p.add_argument("--candidate-sha",required=True);p.add_argument("--branch",required=True);p.add_argument("--output",required=True,type=Path)
 a=p.parse_args();r=validate(a.candidate_root.resolve(),a.trusted_root.resolve(),a.policy.resolve(),a.matrix.resolve(),a.candidate_sha,a.branch)
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(r,sort_keys=True,indent=2,ensure_ascii=False)+"\n")
 print(json.dumps({"decision":r["decision"],"candidate_sha":r["candidate_sha"],"reason_codes":r["reason_codes"],"report_sha256":r["report_sha256"]},sort_keys=True))
 return 0
if __name__=="__main__":raise SystemExit(main())
