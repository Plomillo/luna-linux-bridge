#!/usr/bin/env python3
"""Validate and register the prior C05 artifact without replaying any RUN_ID."""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path
from metagente_luna_s4.c05_resume import build_artifact_report, read_jsonl, verify_artifact_report

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--artifact-root",type=Path,required=True)
    p.add_argument("--current-plans",type=Path)
    p.add_argument("--source-run-id",type=int,required=True)
    p.add_argument("--artifact-id",type=int,required=True)
    p.add_argument("--artifact-name",required=True)
    p.add_argument("--artifact-digest",required=True)
    p.add_argument("--source-head-sha",required=True)
    p.add_argument("--batch-new-executions",type=int,default=0)
    p.add_argument("--output",type=Path)
    p.add_argument("--verify-report",type=Path)
    a=p.parse_args()
    if bool(a.output)==bool(a.verify_report): raise SystemExit("supply exactly one of --output or --verify-report")
    current=read_jsonl(a.current_plans) if a.current_plans else None
    report=build_artifact_report(a.artifact_root,run_id=a.source_run_id,artifact_id=a.artifact_id,
        artifact_name=a.artifact_name,artifact_digest=a.artifact_digest,source_head_sha=a.source_head_sha,
        current_plans=current,batch_new_executions=a.batch_new_executions)
    if a.verify_report:
        expected=json.loads(a.verify_report.read_text(encoding="utf-8"))
        verify_artifact_report(a.artifact_root,expected,current_plans=current)
        for key in ("source_run_id","artifact_id","artifact_name","artifact_digest","source_head_sha",
                    "ledger_sha256","plans_sha256","population_report_sha256","population_evidence_tree_sha256",
                    "reusable_pass_count","seed"):
            if expected.get(key)!=report.get(key): raise SystemExit("RESUME_REPORT_MISMATCH: "+key)
        print(json.dumps({"resume_validation":"PASS","reusable_pass_count":report["reusable_pass_count"],
            "previous_plan_count":report["previous_plan_count"],"certification":"NOT_GRANTED"},sort_keys=True))
        return
    if a.output.exists(): raise SystemExit("APPEND_ONLY_VIOLATION: refusing to overwrite "+str(a.output))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"resume_validation":"PASS","reusable_pass_count":report["reusable_pass_count"],
        "previous_plan_count":report["previous_plan_count"],"current_plan_count":report["current_plan_count"],
        "new_plan_count":report["new_plan_count"],"not_yet_planned_count":report["not_yet_planned_count"],
        "certification":"NOT_GRANTED"},sort_keys=True))
if __name__=="__main__": main()
