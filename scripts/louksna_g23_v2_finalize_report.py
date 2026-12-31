#!/usr/bin/env python3
"""Bind the G23 ledger PASS to the exact METAGENTE_LUNA release artifacts."""
from __future__ import annotations
import argparse,hashlib,json,re
from pathlib import Path

def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(d):return json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def load(p):return json.loads(p.read_text(encoding="utf-8"))
def main():
 p=argparse.ArgumentParser()
 p.add_argument("--candidate-root",required=True,type=Path)
 p.add_argument("--trusted-root",required=True,type=Path)
 p.add_argument("--evidence-root",required=True,type=Path)
 p.add_argument("--ledger-report",required=True,type=Path)
 p.add_argument("--candidate-sha",required=True)
 p.add_argument("--branch",required=True)
 p.add_argument("--output",required=True,type=Path)
 a=p.parse_args();root=a.candidate_root.resolve();trusted=a.trusted_root.resolve();E=a.evidence_root.resolve()
 ledger=load(a.ledger_report);validation=load(E/"G23_EVIDENCE_VALIDATION.json");verdict=load(E/"G23_VERDICT.json")
 policy=load(trusted/"scripts/louksna_global_scope_policy_v2.json")
 c25=load(E/"reports/C25_INSTALLER_PARITY_VALIDATION.json");c26=load(E/"reports/C26_INDEPENDENT_RELEASE_VALIDATION.json")
 c10=load(E/"reports/METAGENTE_LUNA_CERTIFICATION.json");v12=load(E/"state/v12_campaign_export.json")
 required=[f"G{i:02d}" for i in range(1,25)]
 if ledger.get("decision")!="PASS" or validation.get("decision")!="PASS" or verdict.get("decision")!="PASS":
  raise SystemExit("G23_PRECOMMIT_VALIDATION_NOT_PASS")
 if ledger.get("candidate_sha")!=a.candidate_sha or validation.get("candidate_sha")!=a.candidate_sha:
  raise SystemExit("G23_CANDIDATE_IDENTITY_MISMATCH")
 if ledger.get("required_gate_ids")!=required or ledger.get("gate_count")!=24:
  raise SystemExit("G23_GATE_COVERAGE_INCOMPLETE")
 art=c26["artifacts"];manifest=load(E/"artifacts/CANONICAL_PAYLOAD_MANIFEST.json")
 protocol_refs=[{"path":x["path"],"sha256":x["sha256"]} for x in policy["operational_protocols"]]
 report={
  "schema":"LOUKSNA_GLOBAL_G23_RESULT/2.0",
  "scope_id":policy["scope_id"],"release_scope":policy["release_scope"],
  "candidate_sha":a.candidate_sha,"branch":a.branch,
  "product_identity":{"agent_id":"METAGENTE_LUNA","agent_version":c10.get("version",c10.get("agent_version",c10.get("release_version"))),
                     "certificate_report_sha256":sha((E/"reports/METAGENTE_LUNA_CERTIFICATION.json").read_bytes())},
  "artifact_identity":{"deb_sha256":art["deb_sha256"],"shell_sha256":art["shell_sha256"],
                       "payload_sha256":art["payload_sha256"],"payload_manifest_sha256":sha((E/"artifacts/CANONICAL_PAYLOAD_MANIFEST.json").read_bytes()),
                       "source_snapshot_sha256":c25["source_snapshot"]["sha256"],
                       "build_manifest_sha256":sha((E/"reports/BUILD_MANIFEST.json").read_bytes()),
                       "dependency_manifest_sha256":sha((E/"reports/DEPENDENCY_MANIFEST.json").read_bytes()),
                       "model_manifest_sha256":sha((E/"reports/MODEL_MANIFEST.json").read_bytes()),
                       "piper_configuration_report_sha256":sha((E/"reports/PIPER_CONFIGURATION_REPORT.json").read_bytes())},
  "v12_campaign":{"campaign_id":v12["campaign_id"],"condition_count":v12["condition_count"],
                  "condition_pass_count":v12["condition_pass_count"],"c05_case_count":v12["c05_cases"]["case_count"],
                  "c05_latest_pass_count":v12["c05_cases"]["latest_pass_count"],
                  "c25_task_id":v12["latest_c25_c26_tasks"]["C25"]["task_id"],
                  "c26_task_id":v12["latest_c25_c26_tasks"]["C26"]["task_id"]},
  "operational_protocols":protocol_refs,
  "authority_file":policy["authority_file"],"authority_sha256":policy["authority_sha256"],
  "criteria_source_file":policy["criteria_source_file"],"criteria_source_sha256":policy["criteria_source_sha256"],
  "release_baseline":policy["release_baseline"],
  "evidence_bundle_manifest_sha256":sha((E/"manifest.json").read_bytes()),
  "evidence_validation_sha256":sha((E/"G23_EVIDENCE_VALIDATION.json").read_bytes()),
  "trusted_policy_sha256":ledger["trusted_policy_sha256"],
  "trusted_matrix_sha256":ledger["trusted_matrix_sha256"],
  "decision":"PASS","certification_issued":False,"release_authorized":False,
  "activation_authorized":False,"gate_count":24,"required_gate_ids":required,
  "checked_evidence":ledger["checked_evidence"],"reason_codes":[],
  "independent_evaluator":"GITHUB_ACTIONS_G23_WORKFLOW",
  "issued_at_utc":ledger.get("issued_at_utc")
 }
 verdict.update({"decision":"PASS"})
 (E/"G23_VERDICT.json").write_text(json.dumps(verdict,sort_keys=True,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
 report["verdict_sha256"]=sha((E/"G23_VERDICT.json").read_bytes())
 report["report_sha256"]=sha(canonical(report))
 a.output.parent.mkdir(parents=True,exist_ok=True)
 a.output.write_text(json.dumps(report,sort_keys=True,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
 print(json.dumps({"decision":report["decision"],"candidate_sha":report["candidate_sha"],
                   "report_sha256":report["report_sha256"],"artifact_identity":report["artifact_identity"]},sort_keys=True))
if __name__=="__main__":main()
