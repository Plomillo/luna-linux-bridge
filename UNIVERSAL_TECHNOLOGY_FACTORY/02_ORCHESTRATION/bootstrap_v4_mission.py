#!/usr/bin/env python3
"""Initialize the persistent V4 queue from verified plan packets and prior evidence."""
import argparse, hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mission_controller import MissionController, CONDITIONS

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--plan",required=True,type=Path)
    p.add_argument("--packet-manifest",required=True,type=Path)
    p.add_argument("--state-dir",required=True,type=Path)
    p.add_argument("--source-reconciliation",required=True,type=Path)
    a=p.parse_args()
    plan_raw=a.plan.read_bytes()
    plan_sha=hashlib.sha256(plan_raw).hexdigest()
    manifest=json.loads(a.packet_manifest.read_text(encoding="utf-8"))
    if manifest["plan_sha256"] != plan_sha or manifest["count"] != 22:
        raise SystemExit("V4 packet manifest does not bind to the exact V4 plan")
    source=json.loads(a.source_reconciliation.read_text(encoding="utf-8"))
    if source.get("source_reconciliation") != "PASS" or source.get("c05_execution_eligible") is not False:
        raise SystemExit("source reconciliation missing or incorrectly opens C05 gate")
    m=MissionController(a.state_dir)
    state=m.initialize(str(a.plan),plan_sha)
    # Existing forensic reconciliation is evidence of IN_PROGRESS, not PASS, for C01-C04.
    source_ref=str(a.source_reconciliation)
    for i in range(1,5):
        m.record_prerequisite(f"C{i:02d}","IN_PROGRESS",source_ref)
    for row in manifest["conditions"]:
        condition=row["condition"]
        task="compile-v4-condition-packet"
        m.register_task(condition,task,"PREFLIGHT",idempotent=True)
        m.set_task_status(condition,task,"PASS","sha256:"+row["sha256"])
        m.register_task(condition,"execute-condition","EXECUTE",depends_on=[task],idempotent=False)
    # Record the real prior attempt as failed evidence; it is never overwritten or promoted.
    m.register_task("C05","historical-run-46523281622","PREFLIGHT",idempotent=True)
    m.set_task_status("C05","historical-run-46523281622","FAILED","https://github.com/Plomillo/luna-linux-bridge/actions/runs/46523281622")
    m.set_condition_status("C05","BLOCKED","https://github.com/Plomillo/luna-linux-bridge/actions/runs/46523281622")
    for condition in CONDITIONS[1:]:
        m.set_condition_status(condition,"BLOCKED","sequential predecessor gate; execution not started")
    state=m.status()
    print(json.dumps({
        "mission_id":state["mission_id"],"plan_sha256":state["plan_sha256"],
        "packet_count":manifest["count"],"prerequisites":state["prerequisites"],
        "c05_status":state["conditions"]["C05"]["status"],
        "c06_c26":"BLOCKED_BY_SEQUENTIAL_DEPENDENCIES",
        "schedulable":m.schedulable(),"journal_head":state["journal_head"],
        "event_count":state["event_count"]
    },sort_keys=True))
if __name__=="__main__": main()
