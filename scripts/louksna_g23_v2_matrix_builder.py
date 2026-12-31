#!/usr/bin/env python3
"""Build a hash-bound G23 matrix from the trusted criteria and generated evidence."""
from __future__ import annotations
import argparse,hashlib,json,re
from pathlib import Path

def sha(b:bytes)->str:return hashlib.sha256(b).hexdigest()
def main()->int:
 p=argparse.ArgumentParser()
 p.add_argument("--candidate-root",required=True,type=Path)
 p.add_argument("--trusted-root",required=True,type=Path)
 p.add_argument("--policy",required=True,type=Path)
 p.add_argument("--evidence-root",required=True,type=Path)
 p.add_argument("--output",required=True,type=Path)
 a=p.parse_args();root=a.candidate_root.resolve();trusted=a.trusted_root.resolve();policy=json.loads(a.policy.read_text())
 criteria_name=policy["criteria_source_file"];criteria=(trusted/criteria_name).resolve()
 try:criteria.relative_to(trusted)
 except ValueError:raise SystemExit("CRITERIA_SOURCE_ESCAPES_TRUSTED_ROOT")
 raw=criteria.read_bytes();criteria_sha=sha(raw);assert criteria_sha==policy["criteria_source_sha256"]
 lines=raw.decode("utf-8").splitlines();gates=[]
 pat=re.compile(r"^(G\d{2}) \| ([A-Z0-9_]+) \| (.+)$")
 for no,line in enumerate(lines,1):
  m=pat.match(line)
  if not m:continue
  gid,name,predicate=m.groups()
  ev=a.evidence_root/f"gate_evidence/{gid}.json"
  if not ev.is_file():raise SystemExit("GATE_EVIDENCE_MISSING:"+gid)
  evdoc=json.loads(ev.read_text(encoding="utf-8"))
  if evdoc.get("gate_id")!=gid or evdoc.get("status")!="PASS" or evdoc.get("evidence_validation")!="PASS":
   raise SystemExit("GATE_EVIDENCE_NOT_PASS:"+gid)
  if gid=="G14" and (evdoc.get("applicability")!="NOT_APPLICABLE" or evdoc.get("applicability_verified") is not True):
   raise SystemExit("G14_RELEASE_SCOPE_EXCLUSION_NOT_PROVEN")
  if gid=="G15" and evdoc.get("applicability") is not None:
   raise SystemExit("G15_MUST_REMAIN_APPLICABLE")
  gates.append({
   "gate_id":gid,"canonical_name":name,"acceptance_predicate":line,
   "criterion_source_path":criteria_name,"criterion_start_line":no,"criterion_end_line":no,
   "criterion_sha256":sha((line+"\n").encode()),
   "status":"PASS","evidence":[{"path":str(ev.relative_to(root)),"sha256":sha(ev.read_bytes()),"result":"PASS"}]
  })
 expected=[f"G{i:02d}" for i in range(1,25)]
 if [g["gate_id"] for g in gates]!=expected:raise SystemExit("CRITERIA_GATE_SET_MISMATCH")
 matrix={"schema":"LOUKSNA_CANONICAL_GATE_MATRIX/2.0","source_of_truth":criteria_name,"source_sha256":criteria_sha,"gates":gates}
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(matrix,sort_keys=True,indent=2,ensure_ascii=False)+"\n")
 print(json.dumps({"gate_count":len(gates),"criteria_sha256":criteria_sha,"matrix_sha256":sha(a.output.read_bytes())},sort_keys=True))
 return 0
if __name__=="__main__":raise SystemExit(main())
